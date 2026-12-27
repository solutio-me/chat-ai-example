"""Adaptador entre `ToolRegistry.call(name, arguments, *, context)` (G3) e o port
`ToolExecutor.execute(session_id, name, arguments)` (G1, `application/ports.py`).

Nota de arquitetura registrada pelo G3 e pelo Architect na memória do projeto: as duas
assinaturas divergem de propósito (G3 depende só de B1/B2; G1 só define o port) e
"adaptar `ToolRegistry.call` ao `ToolExecutor` real é trabalho de composição do agente
(G4)" — este módulo é exatamente essa composição, nada mais.

Monta o `ToolContext` a partir da sessão (nunca de `arguments`, que o modelo controla):
`customer_name` vem do `SessionIdentityStore` (passo explícito e determinístico, ver
`identity.py`); `recent_context` vem de um resumo determinístico do histórico da
própria sessão (`ConversationStore`, G1) — só para `handoff_to_human` usar ao preencher
o card do painel.

Decisão de camada (revisão do Revisor Python no G4, #6): a checagem de posse de
agendamento por `session_id` (quem criou via `book_appointment`, não quem se declara
dono depois) é regra de APLICAÇÃO — vive em `ToolRegistry`
(`application/tools/registry.py`, porta `AppointmentOwnership` de
`application/ports.py`), não aqui. Este módulo só adapta a assinatura, sem regra de
negócio própria.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from barber_demo.application.llm import LlmMessage, ToolResult
from barber_demo.application.ports import ConversationStore
from barber_demo.application.tools.context import ToolContext
from barber_demo.interfaces.cli.identity import SessionIdentityStore

_RECENT_CONTEXT_MAX_MESSAGES = 6
_RECENT_CONTEXT_MAX_CHARS = 2000
# `tool` nunca entra no resumo: é o JSON cru que `AgentService` manda de volta ao
# modelo (ver `_tool_result_to_text`), não algo que a equipe precise ler no painel.
_RECENT_CONTEXT_ROLES = frozenset({"user", "assistant"})


@runtime_checkable
class ToolCaller(Protocol):
    """O que este adaptador precisa de `ToolRegistry` (G3): só `call()`, pela mesma
    convenção de `Protocol` estrutural do resto do projeto (`application/ports.py`) —
    permite testar `ToolRegistryExecutor` com um `ToolRegistry` real ou com um fake,
    sem acoplar o tipo a `application.tools.registry`."""

    def call(
        self, name: str, arguments: Mapping[str, object], *, context: ToolContext
    ) -> ToolResult: ...


@dataclass(frozen=True, slots=True)
class RecordedToolCall:
    """Uma chamada de ferramenta de verdade, para a CLI (G4) imprimir a trajetória
    (critério de aceite do ticket: "imprime a trajetória — ferramentas e argumentos").
    Diferente do `ToolEvent` do contrato SSE, que nunca carrega argumentos."""

    session_id: str
    name: str
    arguments: Mapping[str, object]
    ok: bool
    error: str | None = None


def _format_recent_context(history: Sequence[LlmMessage]) -> str:
    """Resumo determinístico das últimas mensagens de usuário/agente da sessão, para
    o card de handoff do painel. Puramente mecânico (fatiar + formatar) — nenhuma
    chamada ao modelo, então não ameaça a estabilidade entre as 3 execuções."""
    recent = [message for message in history if message.role in _RECENT_CONTEXT_ROLES]
    recent = recent[-_RECENT_CONTEXT_MAX_MESSAGES:]
    lines = [f"{message.role}: {message.content}" for message in recent if message.content]
    text = "\n".join(lines)
    return text[:_RECENT_CONTEXT_MAX_CHARS]


@dataclass(slots=True)
class ToolRegistryExecutor:
    """Implementa o port `ToolExecutor` (duck typing, como os demais adaptadores do
    projeto) delegando para um `ToolRegistry` (G3)."""

    registry: ToolCaller
    identity_store: SessionIdentityStore
    conversation_store: ConversationStore
    calls: list[RecordedToolCall] = field(default_factory=list)

    def execute(
        self, session_id: str, name: str, arguments: Mapping[str, object]
    ) -> ToolResult:
        context = ToolContext(
            session_id=session_id,
            customer_name=self.identity_store.customer_name(session_id),
            recent_context=_format_recent_context(self.conversation_store.history(session_id)),
        )
        result = self.registry.call(name, arguments, context=context)

        self.calls.append(
            RecordedToolCall(
                session_id=session_id,
                name=name,
                arguments=arguments,
                ok=result.ok,
                error=result.error,
            )
        )
        return result
