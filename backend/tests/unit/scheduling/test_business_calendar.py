from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from barber_demo.domain.scheduling import BusinessCalendar

_TZ = ZoneInfo("America/Phoenix")
# Mesma semana dos fixtures de `docs/arquitetura-demo.md` §4.2 (NOW = quinta 18/06).
_THU = date(2026, 6, 18)
_FRI = date(2026, 6, 19)
_SAT = date(2026, 6, 20)
_SUN = date(2026, 6, 21)


def _calendar() -> BusinessCalendar:
    return BusinessCalendar(tz=_TZ)


def test_sunday_is_closed() -> None:
    assert _calendar().opening_hours(_SUN) is None


def test_saturday_closes_at_15h() -> None:
    hours = _calendar().opening_hours(_SAT)
    assert hours is not None
    _, closes_at = hours
    assert closes_at.hour == 15


def test_weekday_opens_9h_closes_19h() -> None:
    hours = _calendar().opening_hours(_THU)
    assert hours is not None
    opens_at, closes_at = hours
    assert (opens_at.hour, closes_at.hour) == (9, 19)


def test_candidate_starts_are_ascending_and_30_min_apart() -> None:
    starts = _calendar().candidate_slot_starts(_FRI, timedelta(minutes=30))
    assert starts == sorted(starts)
    assert starts[0] == datetime(2026, 6, 19, 9, 0, tzinfo=_TZ)
    assert all(b - a == timedelta(minutes=30) for a, b in zip(starts, starts[1:], strict=False))


def test_candidate_starts_empty_on_closed_day() -> None:
    assert _calendar().candidate_slot_starts(_SUN, timedelta(minutes=30)) == []


def test_last_candidate_start_leaves_room_for_the_service_duration() -> None:
    # sábado fecha às 15h; a grade só anda de 30 em 30 a partir das 9h, então 14:30
    # (que + 45 min passaria das 15h) fica de fora — o último início é 14:00.
    starts = _calendar().candidate_slot_starts(_SAT, timedelta(minutes=45))
    assert starts[-1] == datetime(2026, 6, 20, 14, 0, tzinfo=_TZ)


def test_fits_within_hours_rejects_closed_day() -> None:
    start = datetime(2026, 6, 21, 10, 0, tzinfo=_TZ)
    assert _calendar().fits_within_hours(start, timedelta(minutes=30)) is False


def test_fits_within_hours_rejects_before_opening() -> None:
    start = datetime(2026, 6, 19, 8, 30, tzinfo=_TZ)
    assert _calendar().fits_within_hours(start, timedelta(minutes=30)) is False


def test_fits_within_hours_rejects_service_that_does_not_fit_before_closing() -> None:
    # sábado 14:45 + barba (20 min) terminaria às 15:05, depois do fechamento.
    too_late = datetime(2026, 6, 20, 14, 45, tzinfo=_TZ)
    assert _calendar().fits_within_hours(too_late, timedelta(minutes=20)) is False

    # 14:30 + 20 min termina exatamente às 14:50, antes do fechamento: cabe.
    fits = datetime(2026, 6, 20, 14, 30, tzinfo=_TZ)
    assert _calendar().fits_within_hours(fits, timedelta(minutes=20)) is True
