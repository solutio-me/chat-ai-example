"""Testes de integração de `PostgresHandoffRepository` contra um Postgres real."""

from __future__ import annotations

import pytest
from psycopg_pool import ConnectionPool

from barber_demo.infrastructure.postgres.handoff_repository import PostgresHandoffRepository
from contract.handoff_repository_contract import assert_handoff_repository_contract

pytestmark = pytest.mark.integration


def test_contract(db_pool: ConnectionPool) -> None:
    """Mesma suíte de comportamento que a futura implementação em memória do B2
    também deve satisfazer — ver `tests/contract/handoff_repository_contract.py`.
    """
    assert_handoff_repository_contract(PostgresHandoffRepository(db_pool))
