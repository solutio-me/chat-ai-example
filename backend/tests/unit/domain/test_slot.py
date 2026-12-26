from datetime import UTC, datetime

import pytest

from barber_demo.domain import InvalidSlotError, Slot

_TZ = UTC


def _at(hour: int) -> datetime:
    return datetime(2026, 12, 27, hour, 0, tzinfo=_TZ)


def test_valid_slot() -> None:
    slot = Slot(start_at=_at(9), end_at=_at(10))
    assert slot.end_at > slot.start_at


def test_rejects_naive_datetime() -> None:
    with pytest.raises(InvalidSlotError):
        Slot(start_at=datetime(2026, 12, 27, 9, 0), end_at=_at(10))  # naive, sem tzinfo


def test_rejects_end_before_start() -> None:
    with pytest.raises(InvalidSlotError):
        Slot(start_at=_at(10), end_at=_at(9))


def test_rejects_empty_interval() -> None:
    with pytest.raises(InvalidSlotError):
        Slot(start_at=_at(9), end_at=_at(9))


@pytest.mark.parametrize(
    ("a_start", "a_end", "b_start", "b_end", "expected"),
    [
        (9, 10, 10, 11, False),  # adjacente, não sobrepõe
        (9, 11, 10, 12, True),  # sobrepõe
        (9, 12, 10, 11, True),  # um contém o outro
        (9, 10, 11, 12, False),  # sem relação
    ],
)
def test_overlaps(a_start: int, a_end: int, b_start: int, b_end: int, expected: bool) -> None:
    a = Slot(start_at=_at(a_start), end_at=_at(a_end))
    b = Slot(start_at=_at(b_start), end_at=_at(b_end))
    assert a.overlaps(b) is expected
    assert b.overlaps(a) is expected
