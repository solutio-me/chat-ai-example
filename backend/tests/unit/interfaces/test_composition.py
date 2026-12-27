"""`build_composition` (G4): falha cedo e com mensagem clara (nunca stack trace de
`psycopg`/`anthropic`) quando falta configuração do agente real — critério de aceite
"sem chave: mensagem clara, sem stack trace". Nenhum destes testes toca rede nem
Postgres: todos falham antes de qualquer conexão."""

from __future__ import annotations

import pytest
from psycopg_pool import PoolTimeout

from barber_demo.infrastructure.config import Settings
from barber_demo.interfaces import composition as composition_module
from barber_demo.interfaces.composition import CompositionError, build_composition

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
