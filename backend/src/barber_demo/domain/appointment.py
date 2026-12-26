"""Agendamento de um serviço por um cliente num horário da agenda."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum, unique

from barber_demo.domain.exceptions import InvalidAppointmentError
from barber_demo.domain.slot import Slot


@unique
class AppointmentStatus(StrEnum):
    """Estado de um `Appointment`. Transições são regra do caso de uso (B1), não do domínio."""

    BOOKED = "booked"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class Appointment:
    """Um horário marcado para um cliente, para um serviço, na agenda.

    Imutável: uma troca de estado (ex.: cancelar) produz um novo `Appointment` via
    `with_status`, nunca muta o existente — o caso de uso decide quando isso é permitido.
    """

    id: str
    customer_name: str
    service_id: str
    slot: Slot
    status: AppointmentStatus = AppointmentStatus.BOOKED

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise InvalidAppointmentError("Appointment.id não pode ser vazio")
        if not self.customer_name.strip():
            raise InvalidAppointmentError("Appointment.customer_name não pode ser vazio")
        if not self.service_id.strip():
            raise InvalidAppointmentError("Appointment.service_id não pode ser vazio")

    def with_status(self, status: AppointmentStatus) -> Appointment:
        """Devolve uma cópia deste agendamento com outro `status`."""
        return Appointment(
            id=self.id,
            customer_name=self.customer_name,
            service_id=self.service_id,
            slot=self.slot,
            status=status,
        )
