from datetime import UTC, datetime

from barber_demo.domain.handoff import Handoff, HandoffReason
from barber_demo.infrastructure.handoff_repository import InMemoryHandoffRepository

_NOW = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)


def _handoff(**overrides: object) -> Handoff:
    fields: dict[str, object] = {
        "id": "ho_1",
        "session_id": "session-1",
        "customer_name": "Alex Demo",
        "reason": HandoffReason.REFUND,
        "reason_raw": "refund",
        "summary": "Cliente pede reembolso do último corte.",
        "context": "",
        "created_at": _NOW,
    }
    fields.update(overrides)
    return Handoff(**fields)  # type: ignore[arg-type]


def test_find_open_for_session_returns_none_when_empty() -> None:
    repo = InMemoryHandoffRepository()
    assert repo.find_open_for_session("session-1") is None


def test_add_then_find_open_for_session_returns_it() -> None:
    repo = InMemoryHandoffRepository()
    handoff = _handoff()
    repo.add(handoff)

    assert repo.find_open_for_session("session-1") is handoff
    assert repo.find_open_for_session("session-2") is None


def test_two_sessions_with_the_same_customer_name_do_not_share_a_handoff() -> None:
    repo = InMemoryHandoffRepository()
    first = _handoff(id="ho_1", session_id="session-1", customer_name="Alex Demo")
    repo.add(first)

    assert repo.find_open_for_session("session-2") is None


def test_resolved_handoff_is_not_returned_as_open() -> None:
    repo = InMemoryHandoffRepository()
    repo.add(_handoff().resolve())

    assert repo.find_open_for_session("session-1") is None


def test_list_open_only_includes_open_handoffs() -> None:
    repo = InMemoryHandoffRepository()
    open_handoff = _handoff(id="ho_1", session_id="session-1")
    resolved_handoff = _handoff(id="ho_2", session_id="session-2").resolve()
    repo.add(open_handoff)
    repo.add(resolved_handoff)

    listed = repo.list_open()

    assert listed == [open_handoff]
