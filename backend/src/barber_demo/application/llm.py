"""Tipos de mensagem, ferramenta e resposta que `application` usa para falar com o
LLM e com as ferramentas — nunca o formato bruto de um SDK de provider.

G1 (loop do agente) e G2 (adaptador Anthropic) ainda não existem; sem estes tipos, quem
codasse contra `LlmClient`/`ToolExecutor` hoje copiaria o formato do SDK da Anthropic
cedo demais (o `application` passaria a depender dele antes da hora). Esses tipos são
o limite: o adaptador de G2 traduz para/do formato da Anthropic, o resto do código só
conhece isto aqui.

Dívida registrada (revisão do B0): `ToolCall.arguments`, `ToolSchema.parameters`,
`ToolResult.data` continuam como `Mapping[str, Any]` — os argumentos/retorno de cada
uma das 4 ferramentas (G3) têm shape próprio, mas ainda não existem casos de uso para
tipá-los. Mesma situação em `application/events.py` (`card` de `AppointmentEvent` e
`HandoffEvent`): o shape é do contrato A0/H1, que ainda está em aberto.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True, slots=True)
class ToolCall:
    """Uma chamada de ferramenta que o modelo propôs, já identificada por nome."""

    id: str
    name: str
    arguments: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class LlmMessage:
    """Uma mensagem da conversa com o modelo (texto do usuário, do agente, ou o
    resultado de uma ferramenta sendo devolvido a ele)."""

    role: Literal["user", "assistant", "tool"]
    content: str
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None


@dataclass(frozen=True, slots=True)
class ToolSchema:
    """A descrição de uma ferramenta oferecida ao modelo (nome, propósito, parâmetros
    em JSON Schema) — o mesmo shape que G3 (registro de ferramentas) vai produzir."""

    name: str
    description: str
    parameters: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class LlmResponse:
    """O que o modelo respondeu: texto, e/ou ferramentas que quer chamar."""

    text: str
    tool_calls: tuple[ToolCall, ...] = ()


@dataclass(frozen=True, slots=True)
class ToolResult:
    """O resultado de executar uma ferramenta, para devolver ao modelo."""

    ok: bool
    data: Mapping[str, Any] = field(default_factory=dict)
    error: str | None = None
