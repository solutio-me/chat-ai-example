import pytest

from barber_demo.infrastructure.config import Settings, SettingsError


def test_defaults_when_env_is_empty() -> None:
    settings = Settings.from_env({})
    assert settings.business_tz == "UTC"
    assert settings.now_override is None
    assert settings.agent_mode == "scripted"
    assert settings.use_mcp is False
    assert settings.cors_allow_origins == ()


def test_reads_every_declared_env_var() -> None:
    settings = Settings.from_env(
        {
            "BUSINESS_TZ": "America/Sao_Paulo",
            "NOW": "2026-12-27T15:00:00+00:00",
            "DATABASE_URL": "postgresql://user:pw@localhost/barber",
            "ANTHROPIC_API_KEY": "sk-test-secret",
            "ANTHROPIC_MODEL": "some-model",
            "AGENT_MODE": "real",
            "USE_MCP": "true",
        }
    )
    assert settings.business_tz == "America/Sao_Paulo"
    assert settings.now_override == "2026-12-27T15:00:00+00:00"
    assert settings.database_url == "postgresql://user:pw@localhost/barber"
    assert settings.anthropic_api_key == "sk-test-secret"
    assert settings.anthropic_model == "some-model"
    assert settings.agent_mode == "real"
    assert settings.use_mcp is True


def test_cors_allow_origins_splits_strips_and_drops_empty_entries() -> None:
    settings = Settings.from_env(
        {"CORS_ALLOW_ORIGINS": "http://localhost:5173, http://127.0.0.1:5173 ,,"}
    )
    assert settings.cors_allow_origins == ("http://localhost:5173", "http://127.0.0.1:5173")


def test_repr_never_leaks_secrets() -> None:
    settings = Settings.from_env(
        {
            "DATABASE_URL": "postgresql://user:super-secret@localhost/barber",
            "ANTHROPIC_API_KEY": "sk-should-not-appear",
        }
    )
    rendered = repr(settings)
    assert "super-secret" not in rendered
    assert "sk-should-not-appear" not in rendered
    assert "<redacted>" in rendered


def test_redacted_never_leaks_secrets() -> None:
    settings = Settings.from_env(
        {
            "DATABASE_URL": "postgresql://user:super-secret@localhost/barber",
            "ANTHROPIC_API_KEY": "sk-should-not-appear",
        }
    )
    redacted = settings.redacted()
    assert redacted["database_url"] == "<redacted>"
    assert redacted["anthropic_api_key"] == "<redacted>"


def test_agent_mode_is_normalized_case_insensitively() -> None:
    assert Settings.from_env({"AGENT_MODE": "Real"}).agent_mode == "real"
    assert Settings.from_env({"AGENT_MODE": " SCRIPTED "}).agent_mode == "scripted"


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("AGENT_MODE", "production"),
        ("BUSINESS_TZ", "Mars/Olympus_Mons"),
        ("NOW", "not-a-date"),
        ("NOW", "2026-12-27T15:00:00"),  # naive, sem fuso
        ("USE_MCP", "maybe"),
    ],
)
def test_rejects_invalid_values(variable: str, value: str) -> None:
    with pytest.raises(SettingsError, match=variable):
        Settings.from_env({variable: value})


def test_settings_error_never_leaks_secrets_even_when_another_var_is_invalid() -> None:
    with pytest.raises(SettingsError) as excinfo:
        Settings.from_env(
            {
                "AGENT_MODE": "nope",
                "ANTHROPIC_API_KEY": "sk-should-not-appear",
                "DATABASE_URL": "postgresql://user:super-secret@localhost/barber",
            }
        )
    message = str(excinfo.value)
    assert "sk-should-not-appear" not in message
    assert "super-secret" not in message


def test_reports_every_invalid_variable_at_once() -> None:
    with pytest.raises(SettingsError) as excinfo:
        Settings.from_env({"AGENT_MODE": "nope", "USE_MCP": "nope"})
    message = str(excinfo.value)
    assert "AGENT_MODE" in message
    assert "USE_MCP" in message
