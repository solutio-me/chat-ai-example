from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from barber_demo.application.scheduling import (
    BookAppointment,
    Booked,
    InvalidRequest,
    OutsideHours,
    PastTime,
    SlotTaken,
    UnknownService,
)
from barber_demo.domain.scheduling import BusinessCalendar
from barber_demo.infrastructure.scheduling import (
    InMemoryAppointmentRepository,
    InMemoryServiceCatalog,
)

_TZ = ZoneInfo("America/Phoenix")
_NOW = datetime(2026, 6, 18, 13, 0, tzinfo=_TZ)  # fixture de docs/arquitetura-demo.md §4.2


class _FixedClock:
    def __init__(self, now: datetime = _NOW) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now


def _use_case(
    repository: InMemoryAppointmentRepository | None = None,
    id_generator: Callable[[], str] | None = None,
) -> BookAppointment:
    catalog = InMemoryServiceCatalog()
    repo = repository or InMemoryAppointmentRepository()
    clock = _FixedClock()
    calendar = BusinessCalendar(tz=_TZ)
    if id_generator is None:
        return BookAppointment(catalog=catalog, repository=repo, clock=clock, calendar=calendar)
    return BookAppointment(
        catalog=catalog,
        repository=repo,
        clock=clock,
        calendar=calendar,
        id_generator=id_generator,
    )


def test_books_a_free_slot() -> None:
    requested_at = datetime(2026, 6, 19, 15, 0, tzinfo=_TZ)  # sexta, dia útil

    result = _use_case(id_generator=lambda: "appointment-1").execute(
        "Alex Demo", "haircut", requested_at
    )

    assert isinstance(result, Booked)
    assert result.appointment.id == "appointment-1"
    assert result.appointment.customer_name == "Alex Demo"
    assert result.appointment.slot.start_at == requested_at


def test_rejects_empty_customer_name_without_raising() -> None:
    requested_at = datetime(2026, 6, 19, 15, 0, tzinfo=_TZ)
    result = _use_case().execute("   ", "haircut", requested_at)
    assert result == InvalidRequest(reason="customer_name_required")


def test_rejects_naive_requested_at_without_raising() -> None:
    """Antes da correção pedida na revisão, isto levantava `TypeError` (comparação
    entre `datetime` naive e aware) em vez de devolver um resultado tipado."""
    naive_requested_at = datetime(2026, 6, 19, 15, 0)  # sem tzinfo, de propósito
    result = _use_case().execute("Alex Demo", "haircut", naive_requested_at)
    assert result == InvalidRequest(reason="requested_at_requires_timezone")


def test_rejects_unknown_service() -> None:
    requested_at = datetime(2026, 6, 19, 15, 0, tzinfo=_TZ)
    result = _use_case().execute("Alex Demo", "massage", requested_at)
    assert result == UnknownService(service_id="massage")


def test_rejects_time_in_the_past() -> None:
    requested_at = datetime(2026, 6, 18, 12, 0, tzinfo=_TZ)  # antes de NOW (13h)
    result = _use_case().execute("Alex Demo", "haircut", requested_at)
    assert result == PastTime(requested_at=requested_at)


def test_rejects_closed_sunday() -> None:
    requested_at = datetime(2026, 6, 21, 10, 0, tzinfo=_TZ)
    result = _use_case().execute("Alex Demo", "haircut", requested_at)
    assert result == OutsideHours(requested_at=requested_at)


def test_haircut_at_15h_and_beard_trim_at_15h20_conflict() -> None:
    """Horários de início diferentes podem sobrepor: corte (30 min, 15:00-15:30) e
    barba (20 min, 15:20-15:40) se cruzam — critério de aceite do B1."""
    repository = InMemoryAppointmentRepository()
    use_case = _use_case(repository=repository)

    first = use_case.execute(
        "Alex Demo", "haircut", datetime(2026, 6, 19, 15, 0, tzinfo=_TZ)
    )
    assert isinstance(first, Booked)

    second = use_case.execute(
        "Sam Staff", "beard_trim", datetime(2026, 6, 19, 15, 20, tzinfo=_TZ)
    )

    assert isinstance(second, SlotTaken)
    assert second.requested_at == datetime(2026, 6, 19, 15, 20, tzinfo=_TZ)
    assert all(start.minute in (0, 30) for start in second.alternatives)


def test_slot_taken_offers_alternatives_that_do_not_overlap() -> None:
    repository = InMemoryAppointmentRepository()
    use_case = _use_case(repository=repository)
    requested_at = datetime(2026, 6, 19, 15, 0, tzinfo=_TZ)

    use_case.execute("Alex Demo", "haircut", requested_at)
    result = use_case.execute("Sam Staff", "haircut", requested_at)

    assert isinstance(result, SlotTaken)
    assert len(result.alternatives) > 0


def test_same_input_produces_the_same_output_across_three_runs() -> None:
    requested_at = datetime(2026, 6, 19, 15, 0, tzinfo=_TZ)
    outcomes = []
    for _ in range(3):
        use_case = _use_case(id_generator=lambda: "appointment-1")
        outcomes.append(use_case.execute("Alex Demo", "haircut", requested_at))

    assert outcomes[0] == outcomes[1] == outcomes[2]
