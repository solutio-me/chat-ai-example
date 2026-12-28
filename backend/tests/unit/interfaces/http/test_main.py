"""Testes de `main._ping_database` (revisão do #22, item 4; decisão do PM): decide de
verdade o campo `db` de `GET /health`, sem precisar de um terceiro valor fora do
contrato (`docs/api-contract.md` §9 só permite "ok"/"down").

Também `main._build_app` (H3, #34): decide, por `AGENT_MODE`, se compõe o agente real
(`build_composition`, G4) e passa seus repositórios Postgres a `create_app`, ou se
segue com os defaults em memória de `create_app` (modo `scripted`, inalterado). Nenhum
destes testes toca rede nem Postgres de verdade: `build_composition` e `create_app`
são substituídos por fakes.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from barber_demo.application.events import AgentEvent
from barber_demo.infrastructure.config import Settings
from barber_demo.interfaces.composition import CompositionError, RealChatAgentService
from barber_demo.interfaces.http import main as main_module
from barber_demo.interfaces.http.main import _ping_database


def test_ping_database_returns_false_for_an_unreachable_host() -> None:
    # Porta improvável de ter algo escutando, timeout curto embutido na função: não
    # deve travar o teste mesmo sem rede.
    assert _ping_database("postgresql://demo:x@127.0.0.1:1/nope") is False


def _settings(**overrides: str) -> Settings:
    env: dict[str, str] = {"AGENT_MODE": "scripted", **overrides}
    return Settings.from_env(env)


def test_scripted_mode_never_calls_build_composition(monkeypatch: pytest.MonkeyPatch) -> None:
    def _must_not_be_called(settings: Settings) -> object:
        raise AssertionError("build_composition não deveria ser chamado em AGENT_MODE=scripted")

    monkeypatch.setattr(main_module, "build_composition", _must_not_be_called)

    app = main_module._build_app(_settings())

    assert app is not None


class _FakeAgentService:
    def respond(self, session_id: str, message: str) -> Iterator[AgentEvent]:
        return iter(())


class _FakeIdentityStore:
    def __init__(self) -> None:
        self.remembered: list[tuple[str, str]] = []

    def remember(self, session_id: str, message: str) -> None:
        self.remembered.append((session_id, message))

    def customer_name(self, session_id: str) -> str:
        return ""


class _FakeToolExecutor:
    def __init__(self) -> None:
        self.identity_store = _FakeIdentityStore()


class _FakeComposition:
    def __init__(self) -> None:
        self.appointment_repo = object()
        self.handoff_repo = object()
        self.service_catalog = object()
        self.clock = object()
        self.agent_service = _FakeAgentService()
        self.tool_executor = _FakeToolExecutor()
        self.closed = False

    def close(self) -> None:
        self.closed = True


def test_real_mode_composes_via_build_composition_and_wires_create_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """H3 (#34), critério de aceite 1: em `AGENT_MODE=real`, `/chat` e o painel devem
    enxergar o MESMO Postgres — aqui provamos que `_build_app` passa os MESMOS
    `appointment_repo`/`handoff_repo`/`service_catalog`/`clock` da composição a
    `create_app`, em vez dos defaults em memória."""
    fake_composition = _FakeComposition()
    monkeypatch.setattr(main_module, "build_composition", lambda settings: fake_composition)

    captured: dict[str, object] = {}

    def _fake_create_app(**kwargs: object) -> object:
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(main_module, "create_app", _fake_create_app)

    settings = _settings(
        AGENT_MODE="real",
        DATABASE_URL="postgresql://demo:x@127.0.0.1:5432/barber_house",
        ANTHROPIC_API_KEY="sk-test-not-real",
        ANTHROPIC_MODEL="claude-test-model",
    )

    main_module._build_app(settings)

    assert captured["appointment_repo"] is fake_composition.appointment_repo
    assert captured["handoff_repo"] is fake_composition.handoff_repo
    assert captured["service_catalog"] is fake_composition.service_catalog
    assert captured["clock"] is fake_composition.clock
    # Bound methods não são o mesmo objeto a cada acesso (`a.close is a.close` é
    # False em CPython) — `==` compara função+instância, que é o que importa aqui.
    assert captured["on_shutdown"] == fake_composition.close

    agent_service = captured["agent_service"]
    assert isinstance(agent_service, RealChatAgentService)
    # O passo de identidade (G4) roda ANTES do respond(), não depois (interfaces/cli/
    # identity.py — o mesmo critério que `interfaces/cli/flow.py` já exige).
    list(agent_service.respond("sess-1", "My name is Alex Demo."))
    assert fake_composition.tool_executor.identity_store.remembered == [
        ("sess-1", "My name is Alex Demo.")
    ]


def test_real_mode_without_config_fails_clearly_without_a_stack_trace(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Critério de aceite 3: sem chave/banco, mensagem clara e `exit 1` — nunca um
    stack trace de `psycopg`/`anthropic` (mesmo critério do G4b para a CLI)."""

    def _raise(settings: Settings) -> object:
        raise CompositionError("Configuração ausente para o agente real: DATABASE_URL.")

    monkeypatch.setattr(main_module, "build_composition", _raise)

    settings = _settings(AGENT_MODE="real")

    with pytest.raises(SystemExit) as exc_info:
        main_module._build_app(settings)

    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "Configuração ausente" in captured.err
    assert "Traceback" not in captured.err
