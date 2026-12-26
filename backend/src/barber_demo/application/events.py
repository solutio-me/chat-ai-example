"""Eventos que o agente emite durante uma conversa, consumidos via SSE pelo frontend.

Rascunho do contrato do épico #1 (`POST /chat` → SSE: `typing`, `token{text}`,
`tool{name,status}`, `appointment{card}`, `handoff{card}`, `done`, `error{code,message}`).
O ticket A0 (#13) congela a forma definitiva em `docs/api-contract.md` e
`contracts/fixtures/`; este módulo só fixa os NOMES e os CAMPOS mínimos para que os
tickets de backend (G1, H1, H2) comecem a codar contra algo estável.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True, slots=True)
class TypingEvent:
    """O agente está processando e ainda não tem texto para mostrar."""

    type: Literal["typing"] = "typing"


@dataclass(frozen=True, slots=True)
class TokenEvent:
    """Um pedaço do texto final da resposta, em streaming."""

    text: str
    type: Literal["token"] = "token"


@dataclass(frozen=True, slots=True)
class ToolEvent:
    """O agente chamou (ou terminou de chamar) uma ferramenta.

    `status` usa os valores do contrato congelado por A0 (`docs/api-contract.md` §1.5):
    "running" (corrigido de "started", nome usado no rascunho do B0, antes do contrato).
    """

    name: str
    status: Literal["running", "ok", "error"]
    type: Literal["tool"] = "tool"


@dataclass(frozen=True, slots=True)
class AppointmentEvent:
    """Um agendamento foi criado ou alterado; `card` é o resumo exibido no painel."""

    card: Mapping[str, Any]
    type: Literal["appointment"] = "appointment"


@dataclass(frozen=True, slots=True)
class HandoffEvent:
    """A conversa foi transferida para a equipe; `card` é o resumo exibido no painel."""

    card: Mapping[str, Any]
    type: Literal["handoff"] = "handoff"


@dataclass(frozen=True, slots=True)
class DoneEvent:
    """Fim da resposta do agente para esta mensagem."""

    type: Literal["done"] = "done"


@dataclass(frozen=True, slots=True)
class ErrorEvent:
    """Algo falhou ao processar a mensagem; `code` é estável, `message` é para humanos."""

    code: str
    message: str
    type: Literal["error"] = "error"


AgentEvent = (
    TypingEvent | TokenEvent | ToolEvent | AppointmentEvent | HandoffEvent | DoneEvent | ErrorEvent
)
