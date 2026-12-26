from datetime import UTC, datetime

import pytest

from barber_demo.domain import (
    Handoff,
    HandoffReason,
    HandoffStatus,
    InvalidHandoffError,
)

_NOW = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)


def test_valid_handoff_defaults_to_open() -> None:
    handoff = Handoff(
        id="handoff-1",
        customer_name="Alex Demo",
        reason=HandoffReason.REFUND,
        summary="Cliente pede reembolso do último corte.",
        created_at=_NOW,
    )
    assert handoff.status is HandoffStatus.OPEN


def test_resolve_returns_new_instance_marked_resolved() -> None:
    handoff = Handoff(
        id="handoff-1",
        customer_name="Alex Demo",
        reason=HandoffReason.REFUND,
        summary="Cliente pede reembolso do último corte.",
        created_at=_NOW,
    )
    resolved = handoff.resolve()

    assert resolved is not handoff
    assert resolved.status is HandoffStatus.RESOLVED
    assert handoff.status is HandoffStatus.OPEN


def test_rejects_blank_summary() -> None:
    with pytest.raises(InvalidHandoffError):
        Handoff(
            id="handoff-1",
            customer_name="Alex Demo",
            reason=HandoffReason.COMPLAINT,
            summary="   ",
            created_at=_NOW,
        )


def test_rejects_naive_created_at() -> None:
    with pytest.raises(InvalidHandoffError):
        Handoff(
            id="handoff-1",
            customer_name="Alex Demo",
            reason=HandoffReason.COMPLAINT,
            summary="Reclamação sobre o atendimento.",
            created_at=datetime(2026, 12, 27, 10, 0),  # naive
        )
