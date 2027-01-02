"""Raiz de composição do agente real (ticket G4, #6): o único lugar que liga
configuração, repositórios Postgres (B3), retrieval (R2/R3), o cliente Anthropic (G2)
e o registro de ferramentas (G3) a um `AgentService` (G1) de verdade, usável por um
processo inteiro — a CLI (`interfaces/cli/flow.py`) e o processo HTTP em
`AGENT_MODE=real` (`interfaces/http/main.py`, ticket H3, #34) reaproveitam a mesma
`build_composition`, sem duplicar esta montagem.

Ativa `AGENT_MODE=real`: tudo aqui é o adaptador de produção de cada port, nunca um
fake de teste. Falhas de configuração (chave ausente, banco ausente) viram
`CompositionError` com mensagem legível, para quem chama (a CLI, ou `main.py`)
devolver só a mensagem ao usuário, nunca um stack trace de `psycopg`/`anthropic`.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from psycopg_pool import ConnectionPool, PoolTimeout

from barber_demo.application.agent.conversation import InMemoryConversationStore
from barber_demo.application.agent.service import AgentService
from barber_demo.application.events import AgentEvent
from barber_demo.application.handoff import HandOffToHuman
from barber_demo.application.knowledge import KnowledgeRetriever
from barber_demo.application.llm import LlmConfigurationError
from barber_demo.application.ports import Clock, LlmClient
from barber_demo.application.scheduling import BookAppointment, CancelAppointment, GetFreeSlots
from barber_demo.application.tools.registry import ToolRegistry
from barber_demo.application.tools.schemas import TOOL_SCHEMAS
from barber_demo.domain.scheduling.business_calendar import BusinessCalendar
from barber_demo.infrastructure.anthropic.client import AnthropicLlmClient
from barber_demo.infrastructure.config import Settings
from barber_demo.infrastructure.embeddings.fastembed_adapter import FastEmbedAdapter
from barber_demo.infrastructure.events.in_process_bus import InProcessEventBus
from barber_demo.infrastructure.langchain.client import LangChainLlmClient
from barber_demo.infrastructure.postgres.appointment_ownership import (
    PostgresAppointmentOwnership,
)
from barber_demo.infrastructure.postgres.appointment_repository import (
    PostgresAppointmentRepository,
)
from barber_demo.infrastructure.postgres.connection import build_pool
from barber_demo.infrastructure.postgres.handoff_repository import PostgresHandoffRepository
from barber_demo.infrastructure.postgres.knowledge_repository import (
    PostgresKnowledgeRepository,
)
from barber_demo.infrastructure.postgres.service_catalog import PostgresServiceCatalog
from barber_demo.interfaces.cli.identity import SessionIdentityStore
from barber_demo.interfaces.cli.tool_executor import ToolRegistryExecutor
from barber_demo.interfaces.http.chat import AgentServiceLike
from barber_demo.interfaces.http.default_clock import SettingsClock


class CompositionError(Exception):
    """Configuração ausente ou inválida para montar o agente real. A mensagem é
    sempre o suficiente para o usuário corrigir sozinho (qual variável, o que fazer) —
    nunca o texto de uma exceção de infraestrutura (`psycopg.OperationalError`,
    `anthropic.AuthenticationError`) nem um stack trace: critério de aceite do G4
    "sem chave: mensagem clara, sem stack trace". Nunca cita um caminho de arquivo
    (ticket G4b, #31: o QA do G4 achou a mensagem antiga citando `backend/.env`,
    desnecessário para o usuário corrigir e granular demais para expor numa
    gravação)."""


_DB_PROBE_TIMEOUT_SECONDS = 5.0
"""Quanto `build_composition` espera, no máximo, por uma conexão com o banco antes de
desistir (ticket G4b, #31). Bem menor que o padrão do `psycopg_pool` (30s, pensado para
uma aplicação de longa duração que pode esperar o banco subir) porque aqui quem espera
é uma pessoa rodando `make flow` na frente da tela: fracassar em poucos segundos com uma
mensagem clara vale mais que esperar o pool inteiro por meio minuto."""


@dataclass(slots=True)
class Composition:
    """Tudo o que `interfaces/cli/flow.py` precisa para rodar o agente real contra o
    Postgres de verdade, mais os repositórios crus para ler o estado final do banco
    (agendamentos, handoffs) depois do fluxo.

    `interfaces/http/main.py` (H3, #34) reaproveita os MESMOS `appointment_repo`,
    `handoff_repo`, `service_catalog` e `clock` daqui para montar o painel
    (`create_app(appointment_repo=..., ...)`) — é assim que `/chat` em `AGENT_MODE=real`
    e o painel (`/appointments`, `/handoffs`, `/events`) enxergam o mesmo Postgres."""

    settings: Settings
    pool: ConnectionPool
    clock: Clock
    agent_service: AgentService
    tool_executor: ToolRegistryExecutor
    appointment_repo: PostgresAppointmentRepository
    handoff_repo: PostgresHandoffRepository
    service_catalog: PostgresServiceCatalog

    def close(self) -> None:
        """Fecha o pool de conexões — chamar sempre ao final do processo (`flow.py`
        usa `try/finally`; `interfaces/http/main.py` passa `self.close` como
        `on_shutdown` de `create_app`), nunca deixar conexões penduradas entre
        execuções do `make flow` nem entre reloads do processo HTTP."""
        self.pool.close()


@dataclass(slots=True)
class RealChatAgentService:
    """Adapta o `AgentService` (G1) de uma `Composition` à forma mínima que `/chat`
    exige (`interfaces.http.chat.AgentServiceLike.respond(session_id, message)`, H2),
    aplicando ANTES de cada turno o mesmo passo de identidade explícito que
    `interfaces/cli/flow.py` aplica (`SessionIdentityStore.remember`, ver
    `interfaces/cli/identity.py`) — sem isso, `customer_name` nunca seria preenchido
    fora do `make flow`, e `cancel_appointment`/`handoff_to_human` veriam sempre uma
    sessão sem nome."""

    agent_service: AgentServiceLike
    identity_store: SessionIdentityStore

    def respond(self, session_id: str, message: str) -> Iterator[AgentEvent]:
        self.identity_store.remember(session_id, message)
        yield from self.agent_service.respond(session_id, message)


def build_http_agent_service(composition: Composition) -> RealChatAgentService:
    """Atalho para `interfaces/http/main.py`: embrulha `composition.agent_service` com
    o passo de identidade, lendo `identity_store` do MESMO `tool_executor` que a
    composição já montou (nunca uma instância nova — perderia o nome aprendido em
    turnos anteriores da sessão)."""
    return RealChatAgentService(
        agent_service=composition.agent_service,
        identity_store=composition.tool_executor.identity_store,
    )


def build_composition(settings: Settings | None = None) -> Composition:
    """Monta a composição real. Levanta `CompositionError` cedo (antes de qualquer
    chamada de rede) se `DATABASE_URL`, `ANTHROPIC_API_KEY` ou `ANTHROPIC_MODEL`
    estiverem ausentes, e cedo também (em poucos segundos, nunca os ~30s do timeout
    padrão do pool) se o Postgres estiver fora do ar — nunca deixa a primeira falha
    acontecer dentro do loop do agente, onde o erro ficaria menos claro e mais lento
    (ticket G4b, #31)."""
    resolved_settings = settings if settings is not None else Settings.from_env()
    _require_real_agent_config(resolved_settings)
    _require_no_remote_tracing(resolved_settings)

    pool = build_pool(resolved_settings.database_url, min_size=1, max_size=5)  # type: ignore[arg-type]
    try:
        _probe_database(pool)
        return _build_composition_with_pool(resolved_settings, pool)
    except Exception:
        pool.close()
        raise


def _probe_database(pool: ConnectionPool) -> None:
    """Sonda a conexão com o banco logo na montagem da composição (ticket G4b, #31).
    Sem isso, um Postgres fora do ar só aparecia dentro do primeiro turno do agente,
    quando algum repositório pedisse uma conexão ao pool — depois de até 30s (o
    timeout padrão do `psycopg_pool`) e com o traceback cru de `PoolTimeout`, nunca
    uma mensagem para a pessoa corrigir."""
    try:
        pool.wait(timeout=_DB_PROBE_TIMEOUT_SECONDS)
    except PoolTimeout as exc:
        raise CompositionError(
            "Não foi possível conectar ao banco de dados em poucos segundos. "
            "Verifique se o Postgres está no ar (make up) e se a URL de conexão "
            "configurada está correta antes de usar o agente real (make flow ou "
            "AGENT_MODE=real no processo HTTP)."
        ) from exc


def _build_composition_with_pool(settings: Settings, pool: ConnectionPool) -> Composition:
    clock: Clock = SettingsClock(settings)
    business_tz = ZoneInfo(settings.business_tz)
    calendar = BusinessCalendar(tz=business_tz)

    appointment_repo = PostgresAppointmentRepository(pool)
    handoff_repo = PostgresHandoffRepository(pool)
    service_catalog = PostgresServiceCatalog(pool)
    knowledge_repo = PostgresKnowledgeRepository(pool)
    appointment_ownership = PostgresAppointmentOwnership(pool)
    event_bus = InProcessEventBus()

    embedding_model = FastEmbedAdapter()
    retriever = KnowledgeRetriever(embedding_model, knowledge_repo)

    get_free_slots = GetFreeSlots(
        catalog=service_catalog, repository=appointment_repo, clock=clock, calendar=calendar
    )
    book_appointment = BookAppointment(
        catalog=service_catalog, repository=appointment_repo, clock=clock, calendar=calendar
    )
    cancel_appointment = CancelAppointment(repository=appointment_repo, clock=clock)
    handoff_to_human = HandOffToHuman(repository=handoff_repo, publisher=event_bus, clock=clock)

    tool_registry = ToolRegistry(
        get_free_slots=get_free_slots,
        book_appointment=book_appointment,
        cancel_appointment=cancel_appointment,
        handoff_to_human=handoff_to_human,
        appointment_ownership=appointment_ownership,
    )

    identity_store = SessionIdentityStore()
    conversation_store = InMemoryConversationStore()
    tool_executor = ToolRegistryExecutor(
        registry=tool_registry,
        identity_store=identity_store,
        conversation_store=conversation_store,
    )

    try:
        llm = _build_llm_client(settings)
    except LlmConfigurationError as exc:
        # Não deveria acontecer (já validado por `_require_real_agent_config` acima),
        # mas se acontecer não é um bug interno para vazar como stack trace — é a
        # mesma mensagem de configuração que o usuário precisa ler.
        raise CompositionError(str(exc)) from exc

    agent_service = AgentService(
        llm=llm,
        tool_executor=tool_executor,
        retriever=retriever,
        conversation_store=conversation_store,
        clock=clock,
        tools=TOOL_SCHEMAS,
    )

    return Composition(
        settings=settings,
        pool=pool,
        clock=clock,
        agent_service=agent_service,
        tool_executor=tool_executor,
        appointment_repo=appointment_repo,
        handoff_repo=handoff_repo,
        service_catalog=service_catalog,
    )


def _build_llm_client(settings: Settings) -> LlmClient:
    """Seleciona o adaptador de `application.ports.LlmClient` por `LLM_BACKEND`
    (ticket L4, #63) — espelha o padrão `USE_MCP` do #46: a troca acontece só aqui,
    `AgentService` recebe sempre o mesmo port e nunca sabe qual adaptador está por
    trás. `Settings` já validou `LLM_BACKEND` em `langchain`/`anthropic`
    (`_parse_llm_backend`), então o `else` abaixo é sempre o caso "anthropic"."""
    if settings.llm_backend == "langchain":
        return LangChainLlmClient(
            api_key=settings.anthropic_api_key, model=settings.anthropic_model
        )
    return AnthropicLlmClient(api_key=settings.anthropic_api_key, model=settings.anthropic_model)


def _require_no_remote_tracing(settings: Settings) -> None:
    """Recusa cedo, com mensagem clara, qualquer sinal de tracing remoto do
    LangChain/LangSmith ligado no ambiente (ticket L4, #63: "garantir ausência de
    tracing remoto"). `langchain-anthropic` só entra em produção quando
    `LLM_BACKEND=langchain`, mas a checagem roda sempre — um `LANGSMITH_API_KEY`
    esquecido no ambiente não deve ficar invisível só porque o backend ativo hoje é
    `anthropic`.

    `settings.remote_tracing_active_vars` cobre as 5 variáveis confirmadas na fonte
    instalada (`_REMOTE_TRACING_ENV_VARS` em `infrastructure/config.py`:
    `LANGCHAIN_TRACING_V2`/`LANGSMITH_TRACING_V2` — `langsmith.utils.tracing_is_enabled`
    — e `LANGCHAIN_TRACING`/`LANGSMITH_TRACING`/`LANGCHAIN_HANDLER` — tracer v1 legado
    em `langchain_core.callbacks.manager`). Nenhum valor de variável é lido por
    `Settings` (só o nome, quando ativa, ou a presença para as chaves), então esta
    mensagem nunca tem segredo para vazar.
    """
    active = [f"{name} ativa" for name in settings.remote_tracing_active_vars]
    if settings.langsmith_api_key_present:
        active.append("LANGSMITH_API_KEY definida")
    if settings.langchain_api_key_present:
        active.append("LANGCHAIN_API_KEY definida")
    if active:
        raise CompositionError(
            "Tracing remoto do LangChain ativo, nunca permitido neste demo: "
            + ", ".join(active)
            + ". Remova essas variáveis de ambiente (e do .env) antes de usar o "
            "agente real."
        )


def _require_real_agent_config(settings: Settings) -> None:
    missing: list[str] = []
    if not settings.database_url:
        missing.append("DATABASE_URL")
    if not settings.anthropic_api_key:
        missing.append("ANTHROPIC_API_KEY")
    if not settings.anthropic_model:
        missing.append("ANTHROPIC_MODEL")
    if missing:
        raise CompositionError(
            "Configuração ausente para o agente real: " + ", ".join(missing) + ". "
            "Defina essas variáveis de ambiente antes de usar o agente real (make "
            "flow ou AGENT_MODE=real no processo HTTP)."
        )
    if settings.agent_mode != "real":
        raise CompositionError(
            f"AGENT_MODE={settings.agent_mode!r}: defina a variável de ambiente "
            "AGENT_MODE=real antes de usar o agente real (make flow ou AGENT_MODE=real "
            "no processo HTTP)."
        )
