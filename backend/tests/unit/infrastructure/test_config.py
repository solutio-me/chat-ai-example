import pytest

from barber_demo.infrastructure.config import Settings, SettingsError


def test_defaults_when_env_is_empty() -> None:
    settings = Settings.from_env({})
    assert settings.business_tz == "UTC"
    assert settings.now_override is None
    assert settings.agent_mode == "scripted"
    assert settings.llm_backend == "anthropic"
    assert settings.remote_tracing_active_vars == ()
    assert settings.langsmith_api_key_present is False
    assert settings.langchain_api_key_present is False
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
            "LLM_BACKEND": "anthropic",
            "USE_MCP": "true",
        }
    )
    assert settings.business_tz == "America/Sao_Paulo"
    assert settings.now_override == "2026-12-27T15:00:00+00:00"
    assert settings.database_url == "postgresql://user:pw@localhost/barber"
    assert settings.anthropic_api_key == "sk-test-secret"
    assert settings.anthropic_model == "some-model"
    assert settings.agent_mode == "real"
    assert settings.llm_backend == "anthropic"
    assert settings.use_mcp is True


def test_llm_backend_defaults_to_anthropic_until_the_user_confirms_the_switch() -> None:
    """Revisão do #63: CLAUDE.md mantém o SDK direto como padrão até o usuário
    confirmar a troca para LangChain — `langchain` já funciona (ticket L4), só não
    é o padrão ainda."""
    assert Settings.from_env({}).llm_backend == "anthropic"
    assert Settings.from_env({"LLM_BACKEND": "anthropic"}).llm_backend == "anthropic"
    assert Settings.from_env({"LLM_BACKEND": "langchain"}).llm_backend == "langchain"
    assert Settings.from_env({"LLM_BACKEND": "LangChain"}).llm_backend == "langchain"


@pytest.mark.parametrize(
    "variable",
    [
        "LANGCHAIN_TRACING_V2",
        "LANGSMITH_TRACING_V2",
        "LANGCHAIN_TRACING",
        "LANGSMITH_TRACING",
        "LANGCHAIN_HANDLER",
    ],
)
def test_each_remote_tracing_var_is_detected_when_active(variable: str) -> None:
    """As 5 variáveis confirmadas na fonte instalada (revisão do #63): v2
    (`LANGCHAIN_TRACING_V2`/`LANGSMITH_TRACING_V2`, `langsmith.utils.tracing_is_enabled`)
    e o tracer v1 legado (`LANGCHAIN_TRACING`/`LANGSMITH_TRACING`/`LANGCHAIN_HANDLER`,
    `langchain_core.callbacks.manager`)."""
    settings = Settings.from_env({variable: "true"})
    assert settings.remote_tracing_active_vars == (variable,)


@pytest.mark.parametrize("falsy_value", ["", "0", "false", "False", "no", "off", "none", "None"])
def test_remote_tracing_vars_with_a_falsy_value_are_not_flagged(falsy_value: str) -> None:
    settings = Settings.from_env({"LANGCHAIN_TRACING_V2": falsy_value})
    assert settings.remote_tracing_active_vars == ()


def test_remote_tracing_vars_with_an_unrecognized_value_are_flagged_anyway() -> None:
    """Guarda de demo deliberadamente mais ampla que os dois parsers reais da lib
    (v2 só aceita o literal "true"; v1 aceita qualquer valor fora de um conjunto
    fixo) — qualquer valor que não seja claramente "desligado" conta como ativo."""
    settings = Settings.from_env({"LANGCHAIN_TRACING_V2": "1"})
    assert settings.remote_tracing_active_vars == ("LANGCHAIN_TRACING_V2",)


def test_multiple_remote_tracing_vars_are_all_reported_in_declared_order() -> None:
    settings = Settings.from_env(
        {"LANGSMITH_TRACING": "true", "LANGCHAIN_TRACING_V2": "true"}
    )
    assert settings.remote_tracing_active_vars == ("LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING")


def test_remote_tracing_env_vars_are_detected_but_never_stored() -> None:
    settings = Settings.from_env(
        {
            "LANGCHAIN_TRACING_V2": "true",
            "LANGSMITH_API_KEY": "ls-should-not-appear",
            "LANGCHAIN_API_KEY": "lc-should-not-appear",
        }
    )
    assert settings.remote_tracing_active_vars == ("LANGCHAIN_TRACING_V2",)
    assert settings.langsmith_api_key_present is True
    assert settings.langchain_api_key_present is True
    rendered = repr(settings)
    assert "ls-should-not-appear" not in rendered
    assert "lc-should-not-appear" not in rendered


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
        ("LLM_BACKEND", "langgraph"),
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
