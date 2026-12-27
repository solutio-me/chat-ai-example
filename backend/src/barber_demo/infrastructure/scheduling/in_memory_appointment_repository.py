"""`AppointmentRepository` (ports.py) em memória, sem banco.

Mesma semântica de sobreposição do Postgres que o B3 vai implementar (`EXCLUDE
USING gist` só sobre `status='booked'`, `docs/arquitetura-demo.md` §4.1) — B3 prova a
paridade contra este adaptador.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from barber_demo.domain.appointment import Appointment, AppointmentStatus
from barber_demo.domain.slot import Slot


@dataclass(slots=True)
class InMemoryAppointmentRepository:
    """`add` é upsert por `id`: é assim que `CancelAppointment` (B1) persiste a troca
    de status sem precisar de um método de atualização separado no port."""

    _by_id: dict[str, Appointment] = field(default_factory=dict)

    def add(self, appointment: Appointment) -> None:
        self._by_id[appointment.id] = appointment

    def get(self, appointment_id: str) -> Appointment | None:
        return self._by_id.get(appointment_id)

    def find_overlapping(self, slot: Slot) -> Sequence[Appointment]:
        return tuple(
            appointment
            for appointment in self._by_id.values()
            if appointment.status is AppointmentStatus.BOOKED and appointment.slot.overlaps(slot)
        )

    def list_for_customer(self, customer_name: str) -> Sequence[Appointment]:
        return tuple(
            appointment
            for appointment in self._by_id.values()
            if appointment.customer_name == customer_name
        )

    def list_all(self) -> Sequence[Appointment]:
        """Todos os agendamentos, em qualquer status (painel da equipe, H1). A ordenação
        por `start_at` é responsabilidade de quem lê, não deste repositório."""
        return tuple(self._by_id.values())
