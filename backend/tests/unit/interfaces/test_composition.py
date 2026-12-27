"""`build_composition` (G4): falha cedo e com mensagem clara (nunca stack trace de
`psycopg`/`anthropic`) quando falta configuração do agente real — critério de aceite
"sem chave: mensagem clara, sem stack trace". Nenhum destes testes toca rede nem
Postgres: todos falham antes de qualquer conexão."""

from __future__ import annotations

import pytest

from barber_demo.infrastructure.config import Settings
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
