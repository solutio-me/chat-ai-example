from datetime import UTC, datetime

import pytest

from barber_demo.domain import (
    Appointment,
    AppointmentStatus,
    InvalidAppointmentError,
    Slot,
)

_SLOT = Slot(
    start_at=datetime(2026, 12, 27, 15, 0, tzinfo=UTC),
    end_at=datetime(2026, 12, 27, 15, 30, tzinfo=UTC),
)


def test_valid_appointment_defaults_to_booked() -> None:
    appointment = Appointment(
        id="appt-1", customer_name="Alex Demo", service_id="haircut", slot=_SLOT
    )
    assert appointment.status is AppointmentStatus.BOOKED


def test_with_status_returns_new_immutable_instance() -> None:
    appointment = Appointment(
        id="appt-1", customer_name="Alex Demo", service_id="haircut", slot=_SLOT
    )
    cancelled = appointment.with_status(AppointmentStatus.CANCELLED)

    assert cancelled is not appointment
    assert cancelled.status is AppointmentStatus.CANCELLED
    assert appointment.status is AppointmentStatus.BOOKED


@pytest.mark.parametrize(
    "kwargs",
    [
        {"id": "", "customer_name": "Alex Demo", "service_id": "haircut", "slot": _SLOT},
        {"id": "appt-1", "customer_name": "", "service_id": "haircut", "slot": _SLOT},
        {"id": "appt-1", "customer_name": "Alex Demo", "service_id": "", "slot": _SLOT},
    ],
)
def test_invalid_appointment_raises(kwargs: dict[str, object]) -> None:
    with pytest.raises(InvalidAppointmentError):
        Appointment(**kwargs)  # type: ignore[arg-type]
