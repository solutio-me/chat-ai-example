"""Suíte de contrato de `HandoffRepository` (`application/ports.py`), independente de
adaptador — mesma ideia de `appointment_repository_contract.py`.
"""

from __future__ import annotations

from datetime import UTC, datetime

from barber_demo.application.ports import HandoffRepository
from barber_demo.domain.handoff import Handoff, HandoffReason, HandoffStatus

_CREATED_AT = datetime(2026, 6, 18, 13, 0, 5, tzinfo=UTC)


def _handoff(
    handoff_id: str,
    *,
    customer_name: str = "Alex Demo",
    reason: HandoffReason = HandoffReason.REFUND,
    summary: str = "Cliente pede reembolso do último corte.",
    status: HandoffStatus = HandoffStatus.OPEN,
) -> Handoff:
    return Handoff(
        id=handoff_id,
        customer_name=customer_name,
        reason=reason,
        summary=summary,
        created_at=_CREATED_AT,
        status=status,
    )


def assert_handoff_repository_contract(repo: HandoffRepository) -> None:
    """Assume `repo` vazio (sem handoffs). Deixa `repo` sujo ao final."""

    assert repo.find_open_for_customer("does-not-exist") is None
    assert list(repo.list_open()) == []

    # add() + find_open_for_customer(): round-trip de todos os campos.
    first = _handoff("contract-1", customer_name="Alex Demo")
    repo.add(first)
    fetched = repo.find_open_for_customer("Alex Demo")
    assert fetched is not None
    assert fetched.reason is HandoffReason.REFUND
    assert fetched.summary == "Cliente pede reembolso do último corte."
    assert fetched.created_at == _CREATED_AT
    assert fetched.status is HandoffStatus.OPEN

    # list_open(): só os que seguem open.
    second = _handoff(
        "contract-2", customer_name="Jamie Demo", reason=HandoffReason.COMPLAINT
    )
    repo.add(second)
    assert {h.id for h in repo.list_open()} == {"contract-1", "contract-2"}

    # add() é upsert por id: é assim que Handoff.resolve() é persistido.
    resolved = first.resolve()
    repo.add(resolved)
    assert repo.find_open_for_customer("Alex Demo") is None
    assert {h.id for h in repo.list_open()} == {"contract-2"}
