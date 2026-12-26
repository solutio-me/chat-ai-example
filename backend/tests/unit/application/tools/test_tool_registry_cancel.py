"""Testes de `ToolRegistry.call("cancel_appointment", ...)` (ticket G3): a identidade
de quem cancela vem sempre de `ToolContext.customer_name` (injetado pelo chamador),
nunca de um argumento do modelo — `cancel_appointment` nem expõe `requester_name` no
schema (ver `test_tool_schemas.py`).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from barber_demo.application.handoff import HandOffToHuman
from barber_demo.application.scheduling import BookAppointment, CancelAppointment, GetFreeSlots
from barber_demo.application.tools import ToolContext, ToolRegistry
from barber_demo.domain.appointment import Appointment, AppointmentStatus
from barber_demo.domain.scheduling import BusinessCalendar
from barber_demo.domain.slot import Slot
from barber_demo.infrastructure.handoff_repository import InMemoryHandoffRepository
from barber_demo.infrastructure.scheduling import (
    InMemoryAppointmentRepository,
    InMemoryServiceCatalog,
)

_TZ = ZoneInfo("America/Phoenix")
_NOW = datetime(2026, 6, 19, 13, 0, tzinfo=_TZ)


class _FixedClock:
    def now(self) -> datetime:
        return _NOW


class _NullPublisher:
    def publish(self, session_id: str, event: object) -> None:
        pass


def _booked(start_at: datetime, *, customer_name: str = "Alex Demo") -> Appointment:
    return Appointment(
        id="a1",
        customer_name=customer_name,
        service_id="haircut",
        slot=Slot(start_at=start_at, end_at=start_at + timedelta(minutes=30)),
    )


def _registry(repository: InMemoryAppointmentRepository) -> ToolRegistry:
    catalog = InMemoryServiceCatalog()
    clock = _FixedClock()
    calendar = BusinessCalendar(tz=_TZ)
    return ToolRegistry(
        get_free_slots=GetFreeSlots(
            catalog=catalog, repository=repository, clock=clock, calendar=calendar
        ),
        book_appointment=BookAppointment(
            catalog=catalog, repository=repository, clock=clock, calendar=calendar
        ),
        cancel_appointment=CancelAppointment(repository=repository, clock=clock),
        handoff_to_human=HandOffToHuman(
            repository=InMemoryHandoffRepository(), publisher=_NullPublisher(), clock=clock
        ),
    )


def test_cancels_with_more_than_2h_notice_using_the_session_identity() -> None:
    repository = InMemoryAppointmentRepository()
    repository.add(_booked(_NOW + timedelta(hours=3)))
    registry = _registry(repository)

    result = registry.call(
        "cancel_appointment",
        {"appointment_id": "a1"},
        context=ToolContext(session_id="session-1", customer_name="Alex Demo"),
    )

    assert result.ok is True
    assert result.data == {"status": "cancelled", "appointment_id": "a1"}
    stored = repository.get("a1")
    assert stored is not None
    assert stored.status is AppointmentStatus.CANCELLED


def test_needs_staff_with_less_than_2h_notice_matches_the_contract_shape() -> None:
    repository = InMemoryAppointmentRepository()
    repository.add(_booked(_NOW + timedelta(hours=1)))
    registry = _registry(repository)

    result = registry.call(
        "cancel_appointment",
        {"appointment_id": "a1"},
        context=ToolContext(session_id="session-1", customer_name="Alex Demo"),
    )

    assert result.ok is False
    assert result.error == "within_2h"
    assert result.data["status"] == "needs_staff"
    assert result.data["reason"] == "within_2h"


def test_a_model_supplied_requester_name_argument_is_ignored() -> None:
    """Mesmo que o modelo tente passar `requester_name` nos argumentos (o schema não
    oferece esse parâmetro, mas nada impede um provider de enviar um a mais), o
    registro usa só `ToolContext.customer_name` para decidir posse."""
    repository = InMemoryAppointmentRepository()
    repository.add(_booked(_NOW + timedelta(hours=3), customer_name="Alex Demo"))
    registry = _registry(repository)

    result = registry.call(
        "cancel_appointment",
        {"appointment_id": "a1", "requester_name": "Someone Else"},
        context=ToolContext(session_id="session-1", customer_name="Alex Demo"),
    )

    assert result.ok is True


def test_cannot_cancel_another_customers_appointment() -> None:
    repository = InMemoryAppointmentRepository()
    repository.add(_booked(_NOW + timedelta(hours=3), customer_name="Alex Demo"))
    registry = _registry(repository)

    result = registry.call(
        "cancel_appointment",
        {"appointment_id": "a1"},
        context=ToolContext(session_id="session-2", customer_name="Someone Else"),
    )

    assert result.ok is False
    assert result.error == "not_authorized"
    stored = repository.get("a1")
    assert stored is not None
    assert stored.status is AppointmentStatus.BOOKED


def test_not_found_for_unknown_appointment_id() -> None:
    registry = _registry(InMemoryAppointmentRepository())

    result = registry.call(
        "cancel_appointment",
        {"appointment_id": "does-not-exist"},
        context=ToolContext(session_id="session-1", customer_name="Alex Demo"),
    )

    assert result.ok is False
    assert result.error == "not_found"


def test_unknown_session_identity_asks_to_establish_the_customers_name() -> None:
    """Sem `customer_name` na sessão (ex.: o cliente ainda não se identificou), o
    caso de uso recusa com `requester_name_required` — nunca uma exceção."""
    repository = InMemoryAppointmentRepository()
    repository.add(_booked(_NOW + timedelta(hours=3)))
    registry = _registry(repository)

    result = registry.call(
        "cancel_appointment",
        {"appointment_id": "a1"},
        context=ToolContext(session_id="session-1"),
    )

    assert result.ok is False
    assert result.error == "requester_name_required"


def test_rejects_malformed_appointment_id_argument_without_raising() -> None:
    registry = _registry(InMemoryAppointmentRepository())

    result = registry.call(
        "cancel_appointment",
        {"appointment_id": 12345},
        context=ToolContext(session_id="session-1", customer_name="Alex Demo"),
    )

    assert result.ok is False
    assert result.error == "invalid_arguments"
