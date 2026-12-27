"""DTOs Pydantic do painel da equipe, espelhando `docs/api-contract.md` §3, §6, §7, §9.

As conversões de entidade de domínio para DTO ficam aqui (não em `domain` nem em
`application`, que não conhecem o formato HTTP) e resolvem duas diferenças conhecidas
entre o domínio (B2, ainda em progresso) e o contrato já congelado (A0):

- `HandoffReason`: os valores do enum de domínio (`cancellation_out_of_policy`, `other`)
  não são literalmente os do contrato (`late_cancellation`, `out_of_scope`);
  `_REASON_TO_API` faz a tradução.
- `HandoffStatus`: o contrato só documenta `"queued"` (handoff aberto); `OPEN` vira
  `"queued"`. `RESOLVED` vira `"resolved"` — extensão não descrita no contrato, mas que
  não o contradiz (nenhum fixture tem handoff resolvido, e `GET /handoffs` só lista os
  abertos via `HandoffRepository.list_open`).
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from barber_demo.application.ports import ServiceCatalog
from barber_demo.domain.appointment import Appointment
from barber_demo.domain.handoff import Handoff, HandoffReason, HandoffStatus

_REASON_TO_API: dict[HandoffReason, str] = {
    HandoffReason.REFUND: "refund",
    HandoffReason.COMPLAINT: "complaint",
    HandoffReason.CANCELLATION_OUT_OF_POLICY: "late_cancellation",
    HandoffReason.OTHER: "out_of_scope",
}

_STATUS_TO_API: dict[HandoffStatus, str] = {
    HandoffStatus.OPEN: "queued",
    HandoffStatus.RESOLVED: "resolved",
}


class AppointmentCard(BaseModel):
    """Espelha `AppointmentCard` do contrato (§3.1)."""

    model_config = ConfigDict(frozen=True)

    confirmation_id: str
    customer_name: str
    service: str
    start_at: datetime
    end_at: datetime
    price_usd: int
    status: str


class HandoffCard(BaseModel):
    """Espelha `HandoffCard` do contrato (§3.2)."""

    model_config = ConfigDict(frozen=True)

    handoff_id: str
    customer_name: str | None
    reason: str
    summary: str
    created_at: datetime
    status: str


class AppointmentsResponse(BaseModel):
    """Corpo de `GET /appointments` (§6)."""

    model_config = ConfigDict(frozen=True)

    appointments: list[AppointmentCard]


class HandoffsResponse(BaseModel):
    """Corpo de `GET /handoffs` (§7)."""

    model_config = ConfigDict(frozen=True)

    handoffs: list[HandoffCard]


class HealthResponse(BaseModel):
    """Corpo de `GET /health` (§9)."""

    model_config = ConfigDict(frozen=True)

    status: str
    mode: str
    db: str
    time: datetime


class ErrorBody(BaseModel):
    """`{"code", "message"}` dentro do envelope de erro (§5)."""

    model_config = ConfigDict(frozen=True)

    code: str
    message: str


class ErrorEnvelope(BaseModel):
    """Envelope único de erro do contrato: `{"error": {"code", "message"}}` (§5)."""

    model_config = ConfigDict(frozen=True)

    error: ErrorBody


def appointment_to_card(appointment: Appointment, catalog: ServiceCatalog) -> AppointmentCard:
    """Converte um `Appointment` de domínio no `AppointmentCard` do contrato.

    Resolve o nome legível e o preço no `ServiceCatalog` (o domínio só guarda
    `service_id`). Um `service_id` ausente do catálogo é um bug de seed/dado, não uma
    entrada do usuário — levanta em vez de inventar nome ou preço.
    """
    service = catalog.get(appointment.service_id)
    if service is None:
        raise ValueError(f"service_id desconhecido no catálogo: {appointment.service_id!r}")
    return AppointmentCard(
        confirmation_id=appointment.id,
        customer_name=appointment.customer_name,
        service=service.name,
        start_at=appointment.slot.start_at,
        end_at=appointment.slot.end_at,
        price_usd=round(service.price_cents / 100),
        status=appointment.status.value,
    )


def handoff_to_card(handoff: Handoff) -> HandoffCard:
    """Converte um `Handoff` de domínio no `HandoffCard` do contrato."""
    return HandoffCard(
        handoff_id=handoff.id,
        customer_name=handoff.customer_name,
        reason=_REASON_TO_API[handoff.reason],
        summary=handoff.summary,
        created_at=handoff.created_at,
        status=_STATUS_TO_API[handoff.status],
    )
