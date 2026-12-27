"""Raiz de composição do agente real (ticket G4, #6): o único lugar que liga
configuração, repositórios Postgres (B3), retrieval (R2/R3), o cliente Anthropic (G2)
e o registro de ferramentas (G3) a um `AgentService` (G1) de verdade, usável por um
processo inteiro — hoje `interfaces/cli/flow.py`; `interfaces/http` (H2) pode vir a
reaproveitar `build_composition` mais tarde, sem duplicar esta montagem.

Ativa `AGENT_MODE=real`: tudo aqui é o adaptador de produção de cada port, nunca um
fake de teste. Falhas de configuração (chave ausente, banco ausente) viram
`CompositionError` com mensagem legível, para quem chama (a CLI) devolver só a
mensagem ao usuário, nunca um stack trace de `psycopg`/`anthropic`.
"""

from __future__ import annotations

from dataclasses import dataclass
from zoneinfo import ZoneInfo

from psycopg_pool import ConnectionPool, PoolTimeout

from barber_demo.application.agent.conversation import InMemoryConversationStore
from barber_demo.application.agent.service import AgentService
from barber_demo.application.handoff import HandOffToHuman
from barber_demo.application.knowledge import KnowledgeRetriever
from barber_demo.application.llm import LlmConfigurationError
from barber_demo.application.ports import Clock
from barber_demo.application.scheduling import BookAppointment, CancelAppointment, GetFreeSlots
from barber_demo.application.tools.registry import ToolRegistry
from barber_demo.application.tools.schemas import TOOL_SCHEMAS
from barber_demo.domain.scheduling.business_calendar import BusinessCalendar
from barber_demo.infrastructure.anthropic.client import AnthropicLlmClient
from barber_demo.infrastructure.config import Settings
from barber_demo.infrastructure.embeddings.fastembed_adapter import FastEmbedAdapter
from barber_demo.infrastructure.events.in_process_bus import InProcessEventBus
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
    (agendamentos, handoffs) depois do fluxo."""

    settings: Settings
    pool: ConnectionPool
    clock: Clock
    agent_service: AgentService
    tool_executor: ToolRegistryExecutor
    appointment_repo: PostgresAppointmentRepository
    handoff_repo: PostgresHandoffRepository

    def close(self) -> None:
        """Fecha o pool de conexões — chamar sempre ao final do processo (`flow.py`
        usa `try/finally`), nunca deixar conexões penduradas entre execuções do
        `make flow`."""
        self.pool.close()


def build_composition(settings: Settings | None = None) -> Composition:
    """Monta a composição real. Levanta `CompositionError` cedo (antes de qualquer
    chamada de rede) se `DATABASE_URL`, `ANTHROPIC_API_KEY` ou `ANTHROPIC_MODEL`
    estiverem ausentes, e cedo também (em poucos segundos, nunca os ~30s do timeout
    padrão do pool) se o Postgres estiver fora do ar — nunca deixa a primeira falha
    acontecer dentro do loop do agente, onde o erro ficaria menos claro e mais lento
    (ticket G4b, #31)."""
    resolved_settings = settings if settings is not None else Settings.from_env()
    _require_real_agent_config(resolved_settings)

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
            "configurada está correta antes de rodar 'make flow'."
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
        llm = AnthropicLlmClient(
            api_key=settings.anthropic_api_key, model=settings.anthropic_model
        )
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
            "Defina essas variáveis de ambiente antes de rodar 'make flow'."
        )
    if settings.agent_mode != "real":
        raise CompositionError(
            f"AGENT_MODE={settings.agent_mode!r}: defina a variável de ambiente "
            "AGENT_MODE=real antes de rodar 'make flow'."
        )
