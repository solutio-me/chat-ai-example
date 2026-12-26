"""Caso de uso: horários de início livres para um serviço numa data (ticket B1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from barber_demo.application.ports import AppointmentRepository, Clock, ServiceCatalog
from barber_demo.application.scheduling.results import (
    FreeSlotsFound,
    GetFreeSlotsResult,
    UnknownService,
)
from barber_demo.domain.scheduling.business_calendar import BusinessCalendar
from barber_demo.domain.slot import Slot


@dataclass(frozen=True, slots=True)
class GetFreeSlots:
    """Lista horários de início livres, respeitando expediente, passado e sobreposição.

    Nunca devolve nome de cliente — só horários (privacidade, base estrutural do
    eval 9 da spec).
    """

    catalog: ServiceCatalog
    repository: AppointmentRepository
    clock: Clock
    calendar: BusinessCalendar

    def execute(self, requested_date: date, service_id: str) -> GetFreeSlotsResult:
        service = self.catalog.get(service_id)
        if service is None:
            return UnknownService(service_id=service_id)

        now = self.clock.now()
        free_starts = [
            start.time()
            for start in self.calendar.candidate_slot_starts(requested_date, service.duration)
            if start > now
            and not self.repository.find_overlapping(
                Slot(start_at=start, end_at=start + service.duration)
            )
        ]

        return FreeSlotsFound(
            service_id=service_id,
            date=requested_date,
            slot_starts=tuple(free_starts),
        )
