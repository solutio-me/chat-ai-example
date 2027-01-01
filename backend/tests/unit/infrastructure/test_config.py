import pytest

from barber_demo.infrastructure.config import Settings, SettingsError


def test_defaults_when_env_is_empty() -> None:
    settings = Settings.from_env({})
    assert settings.business_tz == "UTC"
    assert settings.now_override is None
    assert settings.agent_mode == "scripted"
    assert settings.use_mcp is False
    assert settings.cors_allow_origins == ()
    assert settings.rate_limit_per_minute == 8
    assert settings.rate_limit_per_day == 200
    assert settings.trusted_proxy_hops == 0
    assert settings.panel_api_token is None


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


def test_reads_rate_limit_and_panel_token_vars() -> None:
    settings = Settings.from_env(
        {
            "RATE_LIMIT_PER_MINUTE": "5",
            "RATE_LIMIT_PER_DAY": "50",
            "TRUSTED_PROXY_HOPS": "1",
            "PANEL_API_TOKEN": "s3cr3t",
        }
    )
    assert settings.rate_limit_per_minute == 5
    assert settings.rate_limit_per_day == 50
    assert settings.trusted_proxy_hops == 1
    assert settings.panel_api_token == "s3cr3t"


def test_blank_panel_api_token_is_normalized_to_none() -> None:
    assert Settings.from_env({"PANEL_API_TOKEN": "   "}).panel_api_token is None
    assert Settings.from_env({"PANEL_API_TOKEN": ""}).panel_api_token is None


def test_panel_api_token_is_stripped() -> None:
    assert Settings.from_env({"PANEL_API_TOKEN": "  s3cr3t  "}).panel_api_token == "s3cr3t"


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("RATE_LIMIT_PER_MINUTE", "0"),
        ("RATE_LIMIT_PER_MINUTE", "-1"),
        ("RATE_LIMIT_PER_MINUTE", "nope"),
        ("RATE_LIMIT_PER_DAY", "0"),
        ("RATE_LIMIT_PER_DAY", "nope"),
        ("TRUSTED_PROXY_HOPS", "-1"),
        ("TRUSTED_PROXY_HOPS", "nope"),
    ],
)
def test_rejects_invalid_rate_limit_and_proxy_values(variable: str, value: str) -> None:
    with pytest.raises(SettingsError, match=variable):
        Settings.from_env({variable: value})


def test_panel_api_token_never_leaks_in_repr_or_redacted() -> None:
    settings = Settings.from_env({"PANEL_API_TOKEN": "s3cr3t-token"})
    assert "s3cr3t-token" not in repr(settings)
    assert settings.redacted()["panel_api_token"] == "<redacted>"
