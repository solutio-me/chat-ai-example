"""Suíte de contrato de `HandoffRepository` (`application/ports.py`), independente de
adaptador — mesma ideia de `appointment_repository_contract.py`. Rodada contra
`InMemoryHandoffRepository` (B2) em
`tests/unit/infrastructure/test_repository_contract_parity.py` e contra
`PostgresHandoffRepository` (B3) em `tests/integration/postgres/`.
"""

from __future__ import annotations

from datetime import UTC, datetime

from barber_demo.application.ports import HandoffRepository
from barber_demo.domain.handoff import Handoff, HandoffReason, HandoffStatus

_CREATED_AT = datetime(2026, 6, 18, 13, 0, 5, tzinfo=UTC)


def _handoff(
    handoff_id: str,
    *,
    session_id: str = "session-1",
    customer_name: str = "Alex Demo",
    reason: HandoffReason = HandoffReason.REFUND,
    summary: str = "Cliente pede reembolso do último corte.",
    status: HandoffStatus = HandoffStatus.OPEN,
) -> Handoff:
    return Handoff(
        id=handoff_id,
        session_id=session_id,
        customer_name=customer_name,
        reason=reason,
        reason_raw="I want a refund.",
        summary=summary,
        context="Cliente reclamou do último corte antes de pedir reembolso.",
        created_at=_CREATED_AT,
        status=status,
    )


def assert_handoff_repository_contract(repo: HandoffRepository) -> None:
    """Assume `repo` vazio (sem handoffs). Deixa `repo` sujo ao final."""

    assert repo.find_open_for_session("does-not-exist") is None
    assert list(repo.list_open()) == []

    # add() + find_open_for_session(): round-trip de todos os campos.
    first = _handoff("contract-1", session_id="session-alex")
    repo.add(first)
    fetched = repo.find_open_for_session("session-alex")
    assert fetched is not None
    assert fetched.customer_name == "Alex Demo"
    assert fetched.reason is HandoffReason.REFUND
    assert fetched.reason_raw == "I want a refund."
    assert fetched.summary == "Cliente pede reembolso do último corte."
    assert fetched.context == "Cliente reclamou do último corte antes de pedir reembolso."
    assert fetched.created_at == _CREATED_AT
    assert fetched.status is HandoffStatus.OPEN

    # A chave é session_id, não customer_name: duas sessões podem compartilhar nome.
    same_name_other_session = _handoff(
        "contract-2", session_id="session-other-alex", customer_name="Alex Demo"
    )
    repo.add(same_name_other_session)
    assert repo.find_open_for_session("session-alex") is not None
    assert repo.find_open_for_session("session-other-alex") is not None

    # list_open(): só os que seguem open.
    third = _handoff(
        "contract-3", session_id="session-jamie", customer_name="Jamie Demo",
        reason=HandoffReason.COMPLAINT,
    )
    repo.add(third)
    assert {h.id for h in repo.list_open()} == {"contract-1", "contract-2", "contract-3"}

    # add() é upsert por id: é assim que Handoff.resolve() é persistido.
    resolved = first.resolve()
    repo.add(resolved)
    assert repo.find_open_for_session("session-alex") is None
    assert {h.id for h in repo.list_open()} == {"contract-2", "contract-3"}
