"""`build_composition` (G4): falha cedo e com mensagem clara (nunca stack trace de
`psycopg`/`anthropic`) quando falta configuração do agente real — critério de aceite
"sem chave: mensagem clara, sem stack trace". Nenhum destes testes toca rede nem
Postgres: todos falham antes de qualquer conexão."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from psycopg_pool import PoolTimeout

from barber_demo.application.events import AgentEvent, TokenEvent
from barber_demo.infrastructure.anthropic.client import AnthropicLlmClient
from barber_demo.infrastructure.config import Settings
from barber_demo.infrastructure.langchain.client import LangChainLlmClient
from barber_demo.interfaces import composition as composition_module
from barber_demo.interfaces.cli.identity import SessionIdentityStore
from barber_demo.interfaces.composition import (
    CompositionError,
    RealChatAgentService,
    build_composition,
    build_http_agent_service,
)

_BASE_ENV = {
    "DATABASE_URL": "postgresql://user:pass@localhost:5432/db",
    "ANTHROPIC_API_KEY": "sk-test-not-real",
    "ANTHROPIC_MODEL": "claude-test-model",
    "AGENT_MODE": "real",
}


def _settings(**overrides: str | None) -> Settings:
    env = {**_BASE_ENV, **{k: v for k, v in overrides.items() if v is not None}}
    for key, value in overrides.items():
        if value is None:
            env.pop(key, None)
    return Settings.from_env(env)


def test_missing_database_url_raises_a_clear_composition_error() -> None:
    settings = _settings(DATABASE_URL=None)

    with pytest.raises(CompositionError, match="DATABASE_URL"):
        build_composition(settings)


def test_missing_anthropic_api_key_raises_a_clear_composition_error() -> None:
    settings = _settings(ANTHROPIC_API_KEY=None)

    with pytest.raises(CompositionError, match="ANTHROPIC_API_KEY"):
        build_composition(settings)


def test_missing_anthropic_model_raises_a_clear_composition_error() -> None:
    settings = _settings(ANTHROPIC_MODEL=None)

    with pytest.raises(CompositionError, match="ANTHROPIC_MODEL"):
        build_composition(settings)


def test_agent_mode_scripted_is_rejected_for_the_real_composition() -> None:
    settings = _settings(AGENT_MODE="scripted")

    with pytest.raises(CompositionError, match="AGENT_MODE"):
        build_composition(settings)


def test_composition_error_message_never_contains_the_api_key() -> None:
    settings = _settings(ANTHROPIC_API_KEY=None)

    with pytest.raises(CompositionError) as exc_info:
        build_composition(settings)

    assert "sk-test-not-real" not in str(exc_info.value)


@pytest.mark.parametrize(
    "overrides",
    [
        {"DATABASE_URL": None},
        {"ANTHROPIC_API_KEY": None},
        {"ANTHROPIC_MODEL": None},
        {"AGENT_MODE": "scripted"},
    ],
)
def test_composition_error_message_never_names_a_config_file_path(
    overrides: dict[str, str | None],
) -> None:
    """Ticket G4b, #31: o QA do G4 achou a mensagem antiga citando `backend/.env` —
    um caminho de arquivo que não ajuda quem roda a demo de outro diretório e é
    informação granular demais para aparecer numa gravação de tela."""
    settings = _settings(**overrides)

    with pytest.raises(CompositionError) as exc_info:
        build_composition(settings)

    message = str(exc_info.value)
    assert ".env" not in message
    assert "backend/" not in message


def test_build_llm_client_selects_anthropic_by_default() -> None:
    """Ticket L4 (#63): `LLM_BACKEND` não setado -> `AnthropicLlmClient`. CLAUDE.md
    mantém o SDK direto como padrão até o usuário confirmar a troca para LangChain —
    ver revisão do #63. `LLM_BACKEND=langchain` já funciona (próximo teste), só não
    é o padrão ainda."""
    settings = _settings()

    llm = composition_module._build_llm_client(settings)

    assert isinstance(llm, AnthropicLlmClient)


def test_build_llm_client_selects_langchain_when_requested() -> None:
    """`LLM_BACKEND=langchain` troca para o adaptador novo (ticket L2/#61) sem tocar
    `AgentService` nem o resto da composição (espelha o padrão `USE_MCP`)."""
    settings = _settings(LLM_BACKEND="langchain")

    llm = composition_module._build_llm_client(settings)

    assert isinstance(llm, LangChainLlmClient)


def test_build_llm_client_rolls_back_to_anthropic_when_explicitly_requested() -> None:
    """Ticket L6 (#65): decisão registrada de manter `AnthropicLlmClient` como
    fallback/rollback DOCUMENTADO, não um código de transição a apagar depois. Este
    teste prova o rollback em si — `LLM_BACKEND=anthropic` sempre volta ao SDK direto,
    independente do que uma versão futura vier a usar como padrão — e não só o caso
    "variável ausente" do teste de default acima, que deixaria de cobrir o rollback no
    dia em que o padrão virar `langchain`."""
    settings = _settings(LLM_BACKEND="anthropic")

    llm = composition_module._build_llm_client(settings)

    assert isinstance(llm, AnthropicLlmClient)


@pytest.mark.parametrize(
    "overrides",
    [
        {"LANGCHAIN_TRACING_V2": "true"},
        {"LANGSMITH_TRACING_V2": "true"},
        {"LANGCHAIN_TRACING": "true"},
        {"LANGSMITH_TRACING": "true"},
        {"LANGCHAIN_HANDLER": "true"},
        {"LANGSMITH_API_KEY": "ls-should-not-appear"},
        {"LANGCHAIN_API_KEY": "lc-should-not-appear"},
    ],
)
def test_remote_tracing_env_blocks_the_real_composition(
    overrides: dict[str, str],
) -> None:
    """Critério de aceite do L4: nenhuma env de tracing remoto ativa. `build_composition`
    recusa cedo (antes de abrir conexão com o banco) se qualquer uma estiver presente."""
    settings = _settings(**overrides)

    with pytest.raises(CompositionError, match="Tracing remoto"):
        build_composition(settings)


def test_remote_tracing_composition_error_never_leaks_the_key_value() -> None:
    settings = _settings(LANGSMITH_API_KEY="ls-should-not-appear")

    with pytest.raises(CompositionError) as exc_info:
        build_composition(settings)

    assert "ls-should-not-appear" not in str(exc_info.value)


class _FailingProbePool:
    """Substitui o `ConnectionPool` real: nunca toca rede, só finge que a sondagem de
    conexão (`_probe_database`) nunca consegue abrir uma conexão, como um Postgres
    fora do ar faria depois de `_DB_PROBE_TIMEOUT_SECONDS`."""

    def __init__(self) -> None:
        self.closed = False

    def wait(self, timeout: float) -> None:
        raise PoolTimeout(f"pool initialization incomplete after {timeout} sec")

    def close(self) -> None:
        self.closed = True


def test_an_unreachable_database_raises_a_clear_composition_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Antes (ticket G4b, #31): um Postgres fora do ar não era pego aqui — só dentro
    do primeiro turno do agente, quando um repositório pedisse uma conexão ao pool,
    com o `PoolTimeout` cru (traceback) depois de até 30s. Agora `build_composition`
    sonda a conexão e devolve `CompositionError` cedo."""
    settings = _settings()
    fake_pool = _FailingProbePool()
    monkeypatch.setattr(composition_module, "build_pool", lambda *args, **kwargs: fake_pool)

    with pytest.raises(CompositionError, match="banco de dados") as exc_info:
        build_composition(settings)

    assert "PoolTimeout" not in str(exc_info.value)
    assert "Traceback" not in str(exc_info.value)
    assert fake_pool.closed is True


class _FakeAgentService:
    """`AgentService`-like fake: só registra as chamadas, nunca fala com o modelo."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def respond(self, session_id: str, message: str) -> Iterator[AgentEvent]:
        self.calls.append((session_id, message))
        yield TokenEvent(text="ok")


def test_real_chat_agent_service_remembers_identity_before_responding() -> None:
    """H3 (#34): sem este passo, `customer_name` nunca seria preenchido fora de
    `make flow` — `cancel_appointment`/`handoff_to_human` veriam sempre uma sessão
    sem nome quando chamados pelo processo HTTP (ver `interfaces/cli/identity.py`)."""
    agent_service = _FakeAgentService()
    identity_store = SessionIdentityStore()
    wrapped = RealChatAgentService(agent_service=agent_service, identity_store=identity_store)

    events = list(wrapped.respond("sess-1", "My name is Alex Demo."))

    assert identity_store.customer_name("sess-1") == "Alex Demo"
    assert agent_service.calls == [("sess-1", "My name is Alex Demo.")]
    assert events == [TokenEvent(text="ok")]


def test_build_http_agent_service_reuses_the_compositions_identity_store() -> None:
    """Nunca uma `SessionIdentityStore` nova: perderia o nome aprendido em turnos
    anteriores da mesma sessão. `build_http_agent_service` só lê atributos de
    `composition` (duck typing, como o resto do projeto) — um fake mínimo basta."""
    agent_service = _FakeAgentService()
    identity_store = SessionIdentityStore()
    identity_store.remember("sess-1", "My name is Jamie Demo.")

    class _FakeToolExecutor:
        def __init__(self) -> None:
            self.identity_store = identity_store

    class _FakeComposition:
        def __init__(self) -> None:
            self.agent_service = agent_service
            self.tool_executor = _FakeToolExecutor()

    wrapped = build_http_agent_service(_FakeComposition())  # type: ignore[arg-type]

    assert wrapped.identity_store is identity_store
    assert wrapped.identity_store.customer_name("sess-1") == "Jamie Demo"
