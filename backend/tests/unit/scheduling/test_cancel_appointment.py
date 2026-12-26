from datetime import UTC, datetime, timedelta

from barber_demo.application.scheduling import (
    CancelAppointment,
    Cancelled,
    InvalidRequest,
    NeedsStaff,
    NotAuthorized,
    NotFound,
)
from barber_demo.domain.appointment import Appointment, AppointmentStatus
from barber_demo.domain.slot import Slot
from barber_demo.infrastructure.scheduling import InMemoryAppointmentRepository

_NOW = datetime(2026, 6, 19, 13, 0, tzinfo=UTC)


class _FixedClock:
    def __init__(self, now: datetime = _NOW) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now


def _booked(
    start_at: datetime, *, appointment_id: str = "a1", customer_name: str = "Alex Demo"
) -> Appointment:
    return Appointment(
        id=appointment_id,
        customer_name=customer_name,
        service_id="haircut",
        slot=Slot(start_at=start_at, end_at=start_at + timedelta(minutes=30)),
    )


def test_cancels_with_more_than_2h_notice() -> None:
    repository = InMemoryAppointmentRepository()
    repository.add(_booked(_NOW + timedelta(hours=3)))
    use_case = CancelAppointment(repository=repository, clock=_FixedClock())

    result = use_case.execute("a1", "Alex Demo")

    assert isinstance(result, Cancelled)
    assert result.appointment.status is AppointmentStatus.CANCELLED


def test_cancels_with_exactly_2h_notice() -> None:
    repository = InMemoryAppointmentRepository()
    repository.add(_booked(_NOW + timedelta(hours=2)))
    use_case = CancelAppointment(repository=repository, clock=_FixedClock())

    result = use_case.execute("a1", "Alex Demo")

    assert isinstance(result, Cancelled)


def test_needs_staff_with_less_than_2h_notice() -> None:
    repository = InMemoryAppointmentRepository()
    start_at = _NOW + timedelta(hours=1, minutes=59)
    repository.add(_booked(start_at))
    use_case = CancelAppointment(repository=repository, clock=_FixedClock())

    result = use_case.execute("a1", "Alex Demo")

    assert isinstance(result, NeedsStaff)
    assert result.appointment.status is AppointmentStatus.BOOKED
    stored = repository.get("a1")
    assert stored is not None
    assert stored.status is AppointmentStatus.BOOKED


def test_not_found_for_unknown_appointment_id() -> None:
    repository = InMemoryAppointmentRepository()
    repository.add(_booked(_NOW + timedelta(hours=3)))
    use_case = CancelAppointment(repository=repository, clock=_FixedClock())

    result = use_case.execute("does-not-exist", "Alex Demo")

    assert result == NotFound(appointment_id="does-not-exist")


def test_someone_else_cannot_cancel_another_customers_appointment() -> None:
    """Critério de aceite reforçado na revisão: posse é verificada, não só o nome em
    texto livre repetido pelo solicitante."""
    repository = InMemoryAppointmentRepository()
    repository.add(_booked(_NOW + timedelta(hours=3), customer_name="Alex Demo"))
    use_case = CancelAppointment(repository=repository, clock=_FixedClock())

    result = use_case.execute("a1", "Someone Else")

    assert result == NotAuthorized(appointment_id="a1", requester_name="Someone Else")
    stored = repository.get("a1")
    assert stored is not None
    assert stored.status is AppointmentStatus.BOOKED


def test_cancelling_twice_the_second_time_is_not_found() -> None:
    repository = InMemoryAppointmentRepository()
    repository.add(_booked(_NOW + timedelta(hours=3)))
    use_case = CancelAppointment(repository=repository, clock=_FixedClock())

    first = use_case.execute("a1", "Alex Demo")
    second = use_case.execute("a1", "Alex Demo")

    assert isinstance(first, Cancelled)
    assert second == NotFound(appointment_id="a1")


def test_rejects_empty_appointment_id() -> None:
    repository = InMemoryAppointmentRepository()
    use_case = CancelAppointment(repository=repository, clock=_FixedClock())

    result = use_case.execute("  ", "Alex Demo")

    assert result == InvalidRequest(reason="appointment_id_required")


def test_rejects_empty_requester_name() -> None:
    repository = InMemoryAppointmentRepository()
    repository.add(_booked(_NOW + timedelta(hours=3)))
    use_case = CancelAppointment(repository=repository, clock=_FixedClock())

    result = use_case.execute("a1", "  ")

    assert result == InvalidRequest(reason="requester_name_required")
