from datetime import UTC, datetime

from barber_demo.domain.appointment import Appointment, AppointmentStatus
from barber_demo.domain.slot import Slot
from barber_demo.infrastructure.scheduling import InMemoryAppointmentRepository


def _slot(start_hour: int, end_hour: int) -> Slot:
    return Slot(
        start_at=datetime(2026, 6, 19, start_hour, 0, tzinfo=UTC),
        end_at=datetime(2026, 6, 19, end_hour, 0, tzinfo=UTC),
    )


def test_add_then_get_round_trips() -> None:
    repo = InMemoryAppointmentRepository()
    appointment = Appointment(
        id="a1", customer_name="Alex Demo", service_id="haircut", slot=_slot(9, 10)
    )

    repo.add(appointment)

    assert repo.get("a1") == appointment
    assert repo.get("missing") is None


def test_add_is_upsert_by_id() -> None:
    repo = InMemoryAppointmentRepository()
    booked = Appointment(
        id="a1", customer_name="Alex Demo", service_id="haircut", slot=_slot(9, 10)
    )
    repo.add(booked)

    cancelled = booked.with_status(AppointmentStatus.CANCELLED)
    repo.add(cancelled)

    assert repo.get("a1") is not None
    assert repo.get("a1").status is AppointmentStatus.CANCELLED  # type: ignore[union-attr]
    assert len(repo.list_for_customer("Alex Demo")) == 1


def test_find_overlapping_ignores_cancelled_appointments() -> None:
    repo = InMemoryAppointmentRepository()
    cancelled = Appointment(
        id="a1",
        customer_name="Alex Demo",
        service_id="haircut",
        slot=_slot(9, 10),
        status=AppointmentStatus.CANCELLED,
    )
    repo.add(cancelled)

    assert repo.find_overlapping(_slot(9, 10)) == ()


def test_find_overlapping_detects_interval_overlap_not_just_same_start() -> None:
    repo = InMemoryAppointmentRepository()
    repo.add(
        Appointment(id="a1", customer_name="Alex Demo", service_id="haircut", slot=_slot(9, 10))
    )

    overlapping_slot = Slot(
        start_at=datetime(2026, 6, 19, 9, 30, tzinfo=UTC),
        end_at=datetime(2026, 6, 19, 10, 30, tzinfo=UTC),
    )

    assert len(repo.find_overlapping(overlapping_slot)) == 1
    assert repo.find_overlapping(_slot(10, 11)) == ()


def test_list_for_customer_is_case_sensitive_and_scoped() -> None:
    repo = InMemoryAppointmentRepository()
    repo.add(
        Appointment(id="a1", customer_name="Alex Demo", service_id="haircut", slot=_slot(9, 10))
    )
    repo.add(
        Appointment(id="a2", customer_name="Sam Staff", service_id="haircut", slot=_slot(10, 11))
    )

    assert len(repo.list_for_customer("Alex Demo")) == 1
    assert repo.list_for_customer("alex demo") == ()
