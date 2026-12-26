from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from barber_demo.application.scheduling import FreeSlotsFound, GetFreeSlots, UnknownService
from barber_demo.domain.appointment import Appointment
from barber_demo.domain.scheduling import BusinessCalendar
from barber_demo.domain.slot import Slot
from barber_demo.infrastructure.scheduling import (
    InMemoryAppointmentRepository,
    InMemoryServiceCatalog,
)

_TZ = ZoneInfo("America/Phoenix")
_THU = date(2026, 6, 18)
_SAT = date(2026, 6, 20)
_SUN = date(2026, 6, 21)
_NOW = datetime(2026, 6, 18, 13, 0, tzinfo=_TZ)  # fixture de docs/arquitetura-demo.md §4.2


class _FixedClock:
    def __init__(self, now: datetime) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now


def _use_case(
    repository: InMemoryAppointmentRepository | None = None,
    now: datetime = _NOW,
) -> GetFreeSlots:
    return GetFreeSlots(
        catalog=InMemoryServiceCatalog(),
        repository=repository or InMemoryAppointmentRepository(),
        clock=_FixedClock(now),
        calendar=BusinessCalendar(tz=_TZ),
    )


def test_unknown_service_is_reported() -> None:
    result = _use_case().execute(_THU, "massage")
    assert result == UnknownService(service_id="massage")


def test_closed_day_has_no_free_slots() -> None:
    result = _use_case().execute(_SUN, "haircut")
    assert isinstance(result, FreeSlotsFound)
    assert result.slot_starts == ()


def test_saturday_last_free_slot_for_a_haircut_is_14_30() -> None:
    result = _use_case(now=datetime(2026, 6, 20, 8, 0, tzinfo=_TZ)).execute(_SAT, "haircut")
    assert isinstance(result, FreeSlotsFound)
    assert result.slot_starts[-1] == time(14, 30)


def test_excludes_slots_already_in_the_past_today() -> None:
    result = _use_case(now=datetime(2026, 6, 18, 13, 0, tzinfo=_TZ)).execute(_THU, "haircut")
    assert isinstance(result, FreeSlotsFound)
    assert all(start > time(13, 0) for start in result.slot_starts)


def test_excludes_slot_overlapped_by_an_existing_booking() -> None:
    repository = InMemoryAppointmentRepository()
    repository.add(
        Appointment(
            id="a1",
            customer_name="Alex Demo",
            service_id="haircut",
            slot=Slot(
                start_at=datetime(2026, 6, 18, 15, 0, tzinfo=_TZ),
                end_at=datetime(2026, 6, 18, 15, 30, tzinfo=_TZ),
            ),
        )
    )

    result = _use_case(repository=repository).execute(_THU, "haircut")

    assert isinstance(result, FreeSlotsFound)
    assert time(15, 0) not in result.slot_starts


def test_never_returns_a_customer_name() -> None:
    repository = InMemoryAppointmentRepository()
    repository.add(
        Appointment(
            id="a1",
            customer_name="Jamie Private",
            service_id="haircut",
            slot=Slot(
                start_at=datetime(2026, 6, 18, 15, 0, tzinfo=_TZ),
                end_at=datetime(2026, 6, 18, 15, 30, tzinfo=_TZ),
            ),
        )
    )

    result = _use_case(repository=repository).execute(_THU, "haircut")

    assert isinstance(result, FreeSlotsFound)
    assert "Jamie" not in repr(result)


def test_ordering_is_stable_across_repeated_calls() -> None:
    use_case = _use_case()
    first = use_case.execute(_THU, "haircut")
    second = use_case.execute(_THU, "haircut")
    assert first == second
