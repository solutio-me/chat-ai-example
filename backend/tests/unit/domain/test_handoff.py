from datetime import UTC, datetime

import pytest

from barber_demo.domain import (
    Handoff,
    HandoffReason,
    HandoffStatus,
    InvalidHandoffError,
)

_NOW = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)


def _make_handoff(**overrides: object) -> Handoff:
    fields: dict[str, object] = {
        "id": "handoff-1",
        "session_id": "session-1",
        "customer_name": "Alex Demo",
        "reason": HandoffReason.REFUND,
        "reason_raw": "refund",
        "summary": "Cliente pede reembolso do último corte.",
        "context": "Cliente: o corte de ontem saiu torto, quero meu dinheiro de volta.",
        "created_at": _NOW,
    }
    fields.update(overrides)
    return Handoff(**fields)  # type: ignore[arg-type]


def test_valid_handoff_defaults_to_open() -> None:
    handoff = _make_handoff()
    assert handoff.status is HandoffStatus.OPEN


def test_resolve_returns_new_instance_marked_resolved_and_keeps_context() -> None:
    handoff = _make_handoff()
    resolved = handoff.resolve()

    assert resolved is not handoff
    assert resolved.status is HandoffStatus.RESOLVED
    assert resolved.session_id == handoff.session_id
    assert resolved.context == handoff.context
    assert resolved.reason_raw == handoff.reason_raw
    assert handoff.status is HandoffStatus.OPEN


def test_rejects_blank_session_id() -> None:
    with pytest.raises(InvalidHandoffError):
        _make_handoff(session_id="   ")


def test_rejects_blank_summary() -> None:
    with pytest.raises(InvalidHandoffError):
        _make_handoff(reason=HandoffReason.COMPLAINT, summary="   ")


def test_rejects_summary_too_short_to_be_useful() -> None:
    with pytest.raises(InvalidHandoffError):
        _make_handoff(reason=HandoffReason.COMPLAINT, summary="curto")


def test_rejects_naive_created_at() -> None:
    with pytest.raises(InvalidHandoffError):
        _make_handoff(
            reason=HandoffReason.COMPLAINT,
            summary="Reclamação sobre o atendimento.",
            created_at=datetime(2026, 12, 27, 10, 0),  # naive
        )


def test_context_can_be_blank_when_request_has_no_prior_history() -> None:
    handoff = _make_handoff(context="")
    assert handoff.context == ""
