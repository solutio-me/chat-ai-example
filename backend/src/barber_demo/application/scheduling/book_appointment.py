"""Caso de uso: marcar um agendamento, sem sobrepor horários (ticket B1)."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, time

from barber_demo.application.ports import AppointmentRepository, Clock, ServiceCatalog
from barber_demo.application.scheduling.get_free_slots import GetFreeSlots
from barber_demo.application.scheduling.results import (
    BookAppointmentResult,
    Booked,
    InvalidRequest,
    OutsideHours,
    PastTime,
    SlotTaken,
    UnknownService,
)
from barber_demo.domain.appointment import Appointment
from barber_demo.domain.scheduling.business_calendar import BusinessCalendar
from barber_demo.domain.slot import Slot

_MAX_ALTERNATIVES = 3


def _random_id() -> str:
    return str(uuid.uuid4())


@dataclass(frozen=True, slots=True)
class BookAppointment:
    """Marca `customer_name` em `service_id` às `requested_at`, nunca sobrepondo um
    agendamento já marcado (checagem de intervalo, não só de mesmo início).

    Valida a forma da entrada antes de qualquer regra de negócio (`customer_name`
    vazio, `requested_at` sem fuso) e devolve `InvalidRequest` — nunca deixa uma
    exceção de domínio (`InvalidAppointmentError`) ou um `TypeError` de comparação
    `datetime` naive/aware escapar do caso de uso.

    `id_generator` é injetável para os testes afirmarem "mesma entrada, mesma saída"
    sem depender de um UUID aleatório; o padrão (`uuid4`) serve o resto do sistema.
    """

    catalog: ServiceCatalog
    repository: AppointmentRepository
    clock: Clock
    calendar: BusinessCalendar
    id_generator: Callable[[], str] = field(default=_random_id)

    def execute(
        self, customer_name: str, service_id: str, requested_at: datetime
    ) -> BookAppointmentResult:
        if not customer_name.strip():
            return InvalidRequest(reason="customer_name_required")
        if requested_at.tzinfo is None:
            return InvalidRequest(reason="requested_at_requires_timezone")

        service = self.catalog.get(service_id)
        if service is None:
            return UnknownService(service_id=service_id)

        if requested_at <= self.clock.now():
            return PastTime(requested_at=requested_at)

        if not self.calendar.fits_within_hours(requested_at, service.duration):
            return OutsideHours(requested_at=requested_at)

        slot = Slot(start_at=requested_at, end_at=requested_at + service.duration)
        if self.repository.find_overlapping(slot):
            return SlotTaken(
                requested_at=requested_at,
                alternatives=self._nearby_alternatives(requested_at, service_id),
            )

        appointment = Appointment(
            id=self.id_generator(),
            customer_name=customer_name,
            service_id=service_id,
            slot=slot,
        )
        self.repository.add(appointment)
        return Booked(appointment=appointment)

    def _nearby_alternatives(
        self, requested_at: datetime, service_id: str
    ) -> tuple[time, ...]:
        local_date = requested_at.astimezone(self.calendar.tz).date()
        free = GetFreeSlots(
            catalog=self.catalog,
            repository=self.repository,
            clock=self.clock,
            calendar=self.calendar,
        ).execute(local_date, service_id)
        if isinstance(free, UnknownService):
            return ()
        return free.slot_starts[:_MAX_ALTERNATIVES]
