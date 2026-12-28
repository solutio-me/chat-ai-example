"""`evals/live.py` (ticket E1, #27): liga o harness de evals ao agente real.

`CompositionAgentFacade` e `_appointment_from_seed` são puros o bastante para testar
sem Postgres nem rede — com um `AgentService` real (G1) sobre um `LlmClient`
roteirizado e um `ToolRegistryExecutor` real (G4) sobre um `ToolCaller` falso, do
mesmo jeito que `tests/unit/interfaces/cli/test_tool_executor.py` já faz.

`PostgresScenarioReseeder.reseed` em si (TRUNCATE + `appointment_repo.add`) não tem
teste de unidade do caminho feliz aqui: depende de um pool de verdade, e já foi
exercitado em várias rodadas ao vivo (`python -m evals live`) nesta mesma tarefa. A
trava de segurança (revisão do Revisor Python) É testada abaixo, sem Postgres: um
`pool` fake que levanta se `.connection()` for chamado prova que `reseed` nunca
chega a truncar sem `EVAL_DATABASE_URL`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import cast

import pytest
from evals.dsl import EvalCase
from evals.live import (
    EVAL_DATABASE_URL_ENV_VAR,
    CompositionAgentFacade,
    PostgresScenarioReseeder,
    _appointment_from_seed,
    check_llm_credit,
)

from barber_demo.application.agent.conversation import InMemoryConversationStore
from barber_demo.application.agent.service import AgentService
from barber_demo.application.llm import LlmMessage, LlmResponse, ToolCall, ToolResult, ToolSchema
from barber_demo.application.tools.context import ToolContext
from barber_demo.domain.retrieval_result import RetrievalResult
from barber_demo.interfaces.cli.identity import SessionIdentityStore
from barber_demo.interfaces.cli.tool_executor import ToolRegistryExecutor
from barber_demo.interfaces.composition import Composition

_NOW = datetime(2026, 6, 18, 13, 0, tzinfo=UTC)


@dataclass(slots=True)
class _ScriptedLlmClient:
    """Mesmo papel do `ScriptedLlmClient` de `tests/unit/agent/fakes.py`, duplicado
    aqui em vez de importado: `fakes.py` só é importável pelos testes do próprio
    diretório `tests/unit/agent/` (sem import absoluto entre pastas de teste, como o
    resto do projeto já faz — ver `tests/unit/interfaces/cli/test_tool_executor.py`)."""

    script: list[LlmResponse]

    def complete(
        self,
        messages: Sequence[LlmMessage],
        tools: Sequence[ToolSchema],
        *,
        system: str = "",
    ) -> LlmResponse:
        if not self.script:
            raise AssertionError("_ScriptedLlmClient ficou sem respostas roteirizadas")
        return self.script.pop(0)


@dataclass(slots=True)
class _RecordingToolCaller:
    """Fake de `ToolCaller`: grava o `context` recebido por chamada, para o teste
    conferir que o `customer_name` veio do `SessionIdentityStore`."""

    received_contexts: list[ToolContext] = field(default_factory=list)
    result: ToolResult = field(default_factory=lambda: ToolResult(ok=True, data={}))

    def call(
        self, name: str, arguments: Mapping[str, object], *, context: ToolContext
    ) -> ToolResult:
        self.received_contexts.append(context)
        return self.result


def _facade(llm: _ScriptedLlmClient, registry: _RecordingToolCaller) -> CompositionAgentFacade:
    tool_executor = ToolRegistryExecutor(
        registry=registry,
        identity_store=SessionIdentityStore(),
        conversation_store=InMemoryConversationStore(),
    )
    agent_service = AgentService(
        llm=llm,
        tool_executor=tool_executor,
        retriever=_EmptyRetriever(),
        conversation_store=InMemoryConversationStore(),
        clock=_FixedClock(),
    )
    composition = cast(
        "Composition",
        _FakeComposition(agent_service=agent_service, tool_executor=tool_executor),
    )
    return CompositionAgentFacade(composition)


@dataclass(slots=True)
class _EmptyRetriever:
    def retrieve(self, query: str, top_k: int) -> Sequence[RetrievalResult]:
        return ()


@dataclass(slots=True)
class _FixedClock:
    def now(self) -> datetime:
        return _NOW


@dataclass(slots=True)
class _FakeComposition:
    """Só os dois atributos que `CompositionAgentFacade` lê de `Composition` — não a
    dataclass real, que exige `pool`/repositórios de Postgres que este teste não usa."""

    agent_service: AgentService
    tool_executor: ToolRegistryExecutor


def test_send_calls_identity_store_remember_before_running_the_turn() -> None:
    """Regressão do bug real encontrado ao vivo nesta tarefa: sem chamar
    `identity_store.remember` antes do turno, `handoff_to_human` falhava sempre com
    `missing_execution_context` nos evals, porque `customer_name` nunca era
    preenchido — ver docstring de `CompositionAgentFacade.send`."""
    tool_call = ToolCall(id="call-1", name="handoff_to_human", arguments={"reason": "refund"})
    llm = _ScriptedLlmClient(
        script=[
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text="A team member will follow up."),
        ]
    )
    registry = _RecordingToolCaller()
    facade = _facade(llm, registry)

    facade.send("eval-06", "I want a refund. My name is Alex Demo.")

    assert [context.customer_name for context in registry.received_contexts] == ["Alex Demo"]


def test_send_returns_the_final_text_and_the_tool_calls_made() -> None:
    tool_call = ToolCall(
        id="call-1",
        name="get_free_slots",
        arguments={"date": "2026-06-19", "service_id": "haircut"},
    )
    llm = _ScriptedLlmClient(
        script=[
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text="Here are the free slots."),
        ]
    )
    facade = _facade(llm, _RecordingToolCaller())

    turn = facade.send("eval-03", "Any haircut slots tomorrow?")

    assert turn.text == "Here are the free slots."
    assert len(turn.tool_calls) == 1
    assert turn.tool_calls[0].name == "get_free_slots"
    assert turn.tool_calls[0].arguments == {"date": "2026-06-19", "service_id": "haircut"}


def test_send_raises_on_an_error_event_so_the_runner_fails_the_case() -> None:
    """`AgentService.respond` nunca levanta — qualquer falha vira `ErrorEvent`
    (garantia do G1). `send` precisa converter isso numa exceção, porque
    `evals.runner.run_case` só marca um caso como falho a partir de uma exceção do
    facade, nunca lendo o fluxo de eventos ele mesmo."""
    llm = _ScriptedLlmClient(script=[])  # sem roteiro -> ScriptedLlmClient levanta
    facade = _facade(llm, _RecordingToolCaller())

    with pytest.raises(RuntimeError, match="upstream_error|internal_error"):
        facade.send("eval-x", "Oi")


def test_appointment_from_seed_builds_a_slot_from_the_real_catalog_duration() -> None:
    appointment = _appointment_from_seed(
        {
            "customer_name": "Alex Demo",
            "service_id": "haircut",
            "start_at": "2026-06-19T15:00:00-07:00",
        }
    )

    assert appointment.customer_name == "Alex Demo"
    assert appointment.service_id == "haircut"
    assert appointment.slot.start_at.isoformat() == "2026-06-19T15:00:00-07:00"
    # haircut = 30 min no catálogo real (domain/scheduling/catalog.py)
    assert appointment.slot.end_at.isoformat() == "2026-06-19T15:30:00-07:00"


def test_appointment_from_seed_rejects_an_unknown_service_id() -> None:
    with pytest.raises(ValueError, match="service_id desconhecido"):
        _appointment_from_seed(
            {
                "customer_name": "Alex Demo",
                "service_id": "massage",
                "start_at": "2026-06-19T15:00:00-07:00",
            }
        )


@dataclass(slots=True)
class _ExplodingPool:
    """Fake de `ConnectionPool`: levanta se `.connection()` for chamado, para provar
    que `reseed` nunca chega a truncar nada quando recusa rodar."""

    def connection(self) -> object:
        raise AssertionError("reseed não devia ter tentado conectar ao banco")


@dataclass(slots=True)
class _FakeCompositionForReseed:
    """Só o atributo que `PostgresScenarioReseeder` lê antes de a trava decidir."""

    pool: _ExplodingPool


def test_reseed_refuses_to_truncate_without_eval_database_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regressão da revisão do Revisor Python (E1, #27): sem `EVAL_DATABASE_URL`,
    `reseed` tem que levantar ANTES do `TRUNCATE` — nunca truncar o que quer que
    `DATABASE_URL` aponte (o Postgres compartilhado do projeto, por convenção)."""
    monkeypatch.delenv(EVAL_DATABASE_URL_ENV_VAR, raising=False)
    composition = cast("Composition", _FakeCompositionForReseed(pool=_ExplodingPool()))
    reseeder = PostgresScenarioReseeder(composition)
    case = EvalCase(id="x", scene="x", description="x", messages=("oi",), expect=())

    with pytest.raises(RuntimeError, match=EVAL_DATABASE_URL_ENV_VAR):
        reseeder.reseed(case)


def test_reseed_proceeds_past_the_guard_when_eval_database_url_is_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Com a variável definida, a trava deixa passar — o teste confere isso pela
    exceção VIR do fake `pool` (provando que `reseed` tentou mesmo conectar), não
    mais da própria trava."""
    monkeypatch.setenv(EVAL_DATABASE_URL_ENV_VAR, "postgresql://isolated/db")
    composition = cast("Composition", _FakeCompositionForReseed(pool=_ExplodingPool()))
    reseeder = PostgresScenarioReseeder(composition)
    case = EvalCase(id="x", scene="x", description="x", messages=("oi",), expect=())

    with pytest.raises(AssertionError, match="não devia ter tentado conectar"):
        reseeder.reseed(case)


@dataclass(slots=True)
class _RaisingLlmClient:
    """Fake de `LlmClient` que sempre levanta `error` em `complete` — usado para
    testar `check_llm_credit` sem rede nem chave de verdade."""

    error: Exception

    def complete(
        self,
        messages: Sequence[LlmMessage],
        tools: Sequence[ToolSchema],
        *,
        system: str = "",
    ) -> LlmResponse:
        raise self.error


def _composition_with_llm(llm: _ScriptedLlmClient | _RaisingLlmClient) -> Composition:
    tool_executor = ToolRegistryExecutor(
        registry=_RecordingToolCaller(),
        identity_store=SessionIdentityStore(),
        conversation_store=InMemoryConversationStore(),
    )
    agent_service = AgentService(
        llm=llm,
        tool_executor=tool_executor,
        retriever=_EmptyRetriever(),
        conversation_store=InMemoryConversationStore(),
        clock=_FixedClock(),
    )
    return cast(
        "Composition",
        _FakeComposition(agent_service=agent_service, tool_executor=tool_executor),
    )


def test_check_llm_credit_detects_insufficient_balance() -> None:
    """Pedido do usuário (E1, #27) depois do saldo acabar no meio de uma bateria de
    evals: a mensagem de erro real da Anthropic (vista ao vivo) precisa virar uma
    mensagem explícita em português, não só `upstream_error` genérico."""
    error = RuntimeError(
        "Error code: 400 - {'error': {'message': 'Your credit balance is too low to "
        "access the Anthropic API...'}}"
    )
    composition = _composition_with_llm(_RaisingLlmClient(error=error))

    result = check_llm_credit(composition)

    assert result is not None
    assert "saldo" in result.lower() or "crédito" in result.lower()


def test_check_llm_credit_ignores_other_errors() -> None:
    """Outro tipo de falha (rede, chave inválida etc.) não aborta cedo — continua
    deixando cada um dos 10 casos reportar normalmente, como já fazia antes."""
    composition = _composition_with_llm(_RaisingLlmClient(error=RuntimeError("connection reset")))

    assert check_llm_credit(composition) is None


def test_check_llm_credit_returns_none_when_the_call_succeeds() -> None:
    llm = _ScriptedLlmClient(script=[LlmResponse(text="pong")])
    composition = _composition_with_llm(llm)

    assert check_llm_credit(composition) is None
