"""Transferência de uma conversa para uma pessoa da equipe, com resumo."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum, unique

from barber_demo.domain.exceptions import InvalidHandoffError


@unique
class HandoffReason(StrEnum):
    """Por que o agente decidiu não resolver sozinho (ver seção 3 e eval 6/7 da spec)."""

    REFUND = "refund"
    COMPLAINT = "complaint"
    CANCELLATION_OUT_OF_POLICY = "cancellation_out_of_policy"
    OTHER = "other"


@unique
class HandoffStatus(StrEnum):
    """Estado de atendimento pela equipe. Transição é regra do caso de uso (B2)."""

    OPEN = "open"
    RESOLVED = "resolved"


@dataclass(frozen=True, slots=True)
class Handoff:
    """Um pedido de transferência para humano, com o resumo que a equipe vê no painel.

    O agente NUNCA decide reembolso, desconto ou cancelamento fora da política: ele só
    cria um `Handoff` com `reason` e `summary`. Evitar duplicatas é regra do caso de uso
    (B2), não deste tipo.
    """

    id: str
    customer_name: str
    reason: HandoffReason
    summary: str
    created_at: datetime
    status: HandoffStatus = HandoffStatus.OPEN

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise InvalidHandoffError("Handoff.id não pode ser vazio")
        if not self.customer_name.strip():
            raise InvalidHandoffError("Handoff.customer_name não pode ser vazio")
        if not self.summary.strip():
            raise InvalidHandoffError("Handoff.summary não pode ser vazio")
        if self.created_at.tzinfo is None:
            raise InvalidHandoffError("Handoff.created_at exige tzinfo (nunca naive)")

    def resolve(self) -> Handoff:
        """Devolve uma cópia deste handoff marcada como `RESOLVED`."""
        return Handoff(
            id=self.id,
            customer_name=self.customer_name,
            reason=self.reason,
            summary=self.summary,
            created_at=self.created_at,
            status=HandoffStatus.RESOLVED,
        )
