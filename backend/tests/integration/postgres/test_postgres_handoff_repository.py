"""Testes de integração de `PostgresHandoffRepository` contra um Postgres real."""

from __future__ import annotations

import pytest
from psycopg_pool import ConnectionPool

from barber_demo.infrastructure.postgres.handoff_repository import PostgresHandoffRepository
from contract.handoff_repository_contract import assert_handoff_repository_contract

pytestmark = pytest.mark.integration


def test_contract(db_pool: ConnectionPool) -> None:
    """Mesma suíte de comportamento que `InMemoryHandoffRepository` (B2) também
    satisfaz — ver `tests/contract/handoff_repository_contract.py` e
    `tests/unit/infrastructure/test_repository_contract_parity.py`.
    """
    assert_handoff_repository_contract(PostgresHandoffRepository(db_pool))
