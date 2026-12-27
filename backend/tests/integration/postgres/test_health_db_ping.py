"""Testa `main._ping_database` contra um Postgres real (revisão do #22, item 4)."""

from __future__ import annotations

import pytest
from psycopg_pool import ConnectionPool

from barber_demo.interfaces.http.main import _ping_database

pytestmark = pytest.mark.integration


def test_ping_database_returns_true_against_a_live_postgres(db_pool: ConnectionPool) -> None:
    # `db_pool` (conftest.py) já pula o teste se o Postgres não estiver acessível,
    # em vez de falhar por infraestrutura ausente — mesmo critério dos demais testes
    # `integration` deste pacote. `conninfo` pode ser string ou fábrica (psycopg_pool);
    # aqui é sempre string, porque `db_pool` foi criado com uma.
    conninfo = db_pool.conninfo
    database_url = conninfo() if callable(conninfo) else conninfo
    assert _ping_database(database_url) is True
