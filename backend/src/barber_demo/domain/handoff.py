"""Transferência de uma conversa para uma pessoa da equipe, com resumo."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum, unique

from barber_demo.domain.exceptions import InvalidHandoffError

# Abaixo disso o resumo não ajuda a equipe a decidir nada ("curto demais" do critério
# de aceite de B2); não é um limite de negócio real, só uma rede de segurança.
_MIN_SUMMARY_LENGTH = 10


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

    `context` e `reason_raw` existem para que o painel sempre mostre "cliente, pedido,
    contexto" mesmo que o modelo escreva mal o resumo: `context` é o trecho recente da
    conversa injetado pelo sistema (não pelo modelo), e `reason_raw` é o texto original
    que o modelo passou para `reason`, antes da normalização do caso de uso (B2) — nenhum
    dos dois aparece no `HandoffCard` da API (contrato A0), só no registro interno.

    `session_id` é a chave de deduplicação do caso de uso (B2), não `customer_name`:
    `customer_name` é texto livre que duas sessões diferentes podem compartilhar (mesmo
    nome, pessoas diferentes), e tratá-lo como identidade vazaria resumo/contexto de uma
    conversa para o pedido de outra.
    """

    id: str
    session_id: str
    customer_name: str
    reason: HandoffReason
    reason_raw: str
    summary: str
    context: str
    created_at: datetime
    status: HandoffStatus = HandoffStatus.OPEN

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise InvalidHandoffError("Handoff.id não pode ser vazio")
        if not self.session_id.strip():
            raise InvalidHandoffError("Handoff.session_id não pode ser vazio")
        if not self.customer_name.strip():
            raise InvalidHandoffError("Handoff.customer_name não pode ser vazio")
        summary = self.summary.strip()
        if not summary:
            raise InvalidHandoffError("Handoff.summary não pode ser vazio")
        if len(summary) < _MIN_SUMMARY_LENGTH:
            raise InvalidHandoffError(
                f"Handoff.summary muito curto para a equipe decidir "
                f"(mínimo {_MIN_SUMMARY_LENGTH} caracteres): {self.summary!r}"
            )
        if self.created_at.tzinfo is None:
            raise InvalidHandoffError("Handoff.created_at exige tzinfo (nunca naive)")

    def resolve(self) -> Handoff:
        """Devolve uma cópia deste handoff marcada como `RESOLVED`."""
        return Handoff(
            id=self.id,
            session_id=self.session_id,
            customer_name=self.customer_name,
            reason=self.reason,
            reason_raw=self.reason_raw,
            summary=self.summary,
            context=self.context,
            created_at=self.created_at,
            status=HandoffStatus.RESOLVED,
        )
