"""`ToolRegistryExecutor` (G4): adapta `ToolRegistry.call(name, arguments, *, context)`
(G3) ao port `ToolExecutor.execute(session_id, name, arguments)` (G1).

Prova a regra de identidade do projeto (ver "Ownership/identidade" na memória): o
`ToolContext` que chega no registro vem sempre da sessão (`SessionIdentityStore`,
`ConversationStore`), nunca de `arguments` — mesmo que `arguments` contenha algo que
pareça um nome.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from barber_demo.application.agent.conversation import InMemoryConversationStore
from barber_demo.application.llm import LlmMessage, ToolResult
from barber_demo.application.tools.context import ToolContext
from barber_demo.interfaces.cli.identity import SessionIdentityStore
from barber_demo.interfaces.cli.tool_executor import ToolRegistryExecutor


@dataclass(slots=True)
class _RecordingToolCaller:
    """Fake de `ToolCaller` (Protocol de `tool_executor.py`): só grava o `context`
    que recebeu, para o teste conferir sem precisar de um `ToolRegistry` real."""

    received_contexts: list[ToolContext] = field(default_factory=list)
    result: ToolResult = field(default_factory=lambda: ToolResult(ok=True, data={}))
    calls_received: list[tuple[str, Mapping[str, object]]] = field(default_factory=list)

    def call(
        self, name: str, arguments: Mapping[str, object], *, context: ToolContext
    ) -> ToolResult:
        self.received_contexts.append(context)
        self.calls_received.append((name, arguments))
        return self.result


def _build_executor(
    registry: _RecordingToolCaller,
    conversation_store: InMemoryConversationStore | None = None,
) -> ToolRegistryExecutor:
    return ToolRegistryExecutor(
        registry=registry,
        identity_store=SessionIdentityStore(),
        conversation_store=conversation_store or InMemoryConversationStore(),
    )


def test_customer_name_comes_from_the_identity_store_not_from_arguments() -> None:
    registry = _RecordingToolCaller()
    executor = _build_executor(registry)
    executor.identity_store.remember("demo-session", "My name is Alex Demo.")

    # Mesmo que o modelo tente propor um customer_name diferente em arguments, o
    # ToolContext nunca o usa — só o nome que a sessão já conhece.
    executor.execute(
        "demo-session", "book_appointment", {"customer_name": "Someone Else"}
    )

    context = registry.received_contexts[0]
    assert context.session_id == "demo-session"
    assert context.customer_name == "Alex Demo"


def test_unknown_customer_name_defaults_to_empty_string() -> None:
    registry = _RecordingToolCaller()
    executor = _build_executor(registry)

    executor.execute("new-session", "get_free_slots", {})

    assert registry.received_contexts[0].customer_name == ""


def test_recent_context_is_built_from_the_session_conversation_history() -> None:
    registry = _RecordingToolCaller()
    conversation_store = InMemoryConversationStore()
    conversation_store.append(
        "demo-session", LlmMessage(role="user", content="Last time was bad. I want a refund.")
    )
    executor = _build_executor(registry, conversation_store)

    executor.execute("demo-session", "handoff_to_human", {"reason": "refund", "summary": "x"})

    recent_context = registry.received_contexts[0].recent_context
    assert "Last time was bad. I want a refund." in recent_context


def test_recent_context_never_includes_tool_messages() -> None:
    registry = _RecordingToolCaller()
    conversation_store = InMemoryConversationStore()
    conversation_store.append(
        "demo-session",
        LlmMessage(role="tool", content='{"error": "internal", "message": "secret"}'),
    )
    executor = _build_executor(registry, conversation_store)

    executor.execute("demo-session", "handoff_to_human", {"reason": "other", "summary": "x"})

    assert "secret" not in registry.received_contexts[0].recent_context


def test_every_call_is_recorded_with_its_full_arguments_for_the_cli_trajectory() -> None:
    registry = _RecordingToolCaller()
    executor = _build_executor(registry)

    executor.execute("demo-session", "get_free_slots", {"date": "2026-06-19", "service_id": "x"})

    assert len(executor.calls) == 1
    recorded = executor.calls[0]
    assert recorded.name == "get_free_slots"
    assert recorded.arguments == {"date": "2026-06-19", "service_id": "x"}
    assert recorded.ok is True
