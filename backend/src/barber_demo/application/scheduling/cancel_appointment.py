"""Caso de uso: cancelar um agendamento, com a regra das 2 horas (ticket B1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from barber_demo.application.ports import AppointmentRepository, Clock
from barber_demo.application.scheduling.results import (
    CancelAppointmentResult,
    Cancelled,
    InvalidRequest,
    NeedsStaff,
    NotAuthorized,
    NotFound,
)
from barber_demo.domain.appointment import AppointmentStatus

CANCELLATION_WINDOW = timedelta(hours=2)
"""Gratuito a partir de exatamente 2h de antecedência (spec §2: "gratuito até 2 horas
antes"); abaixo disso, a decisão é de uma pessoa da equipe (`NeedsStaff`)."""


@dataclass(frozen=True, slots=True)
class CancelAppointment:
    """Cancela `appointment_id` se `requester_name` for quem marcou e faltarem
    `CANCELLATION_WINDOW` ou mais; senão devolve `NeedsStaff` ou `NotAuthorized`.

    Identifica o agendamento por `appointment_id` (devolvido por `BookAppointment`),
    nunca por nome + horário em texto livre: duas pessoas podem repetir o mesmo nome
    e horário, e um nome de cliente sozinho não prova posse. `requester_name` deve vir
    de uma identidade verificada da sessão (G1/G3), não de texto que o modelo repete —
    o caso de uso só confere igualdade com o dono registrado; não autentica ninguém.
    """

    repository: AppointmentRepository
    clock: Clock

    def execute(self, appointment_id: str, requester_name: str) -> CancelAppointmentResult:
        if not appointment_id.strip():
            return InvalidRequest(reason="appointment_id_required")
        if not requester_name.strip():
            return InvalidRequest(reason="requester_name_required")

        appointment = self.repository.get(appointment_id)
        if appointment is None or appointment.status is not AppointmentStatus.BOOKED:
            return NotFound(appointment_id=appointment_id)

        if appointment.customer_name != requester_name:
            return NotAuthorized(appointment_id=appointment_id, requester_name=requester_name)

        time_until_start = appointment.slot.start_at - self.clock.now()
        if time_until_start < CANCELLATION_WINDOW:
            return NeedsStaff(appointment=appointment)

        cancelled = appointment.with_status(AppointmentStatus.CANCELLED)
        self.repository.add(cancelled)
        return Cancelled(appointment=cancelled)
