"""Fixtures dos testes `integration` deste pacote: tocam um Postgres real.

Pulam (`pytest.skip`) se o banco não estiver acessível — nunca falham por causa de
infraestrutura ausente, só por um bug real (critério de aceite deste ticket: "pulam se
o banco estiver fora"). `DATABASE_URL` vem do ambiente, com o mesmo default das
credenciais/porta de `.env.example` (Docker Compose local, D1), para rodar sem
configuração extra quando `make up` já está de pé.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import psycopg
import pytest
from psycopg_pool import ConnectionPool

from barber_demo.infrastructure.postgres.migrations import migrate

_DEFAULT_DATABASE_URL = "postgresql://demo:change-me-local@127.0.0.1:5432/barber_house"
_SEED_HAIRCUT_SQL = """
INSERT INTO services (id, name, price_cents, duration_minutes)
VALUES ('haircut', 'Haircut', 2500, 30)
ON CONFLICT (id) DO NOTHING
"""


def _database_url() -> str:
    return os.environ.get("DATABASE_URL", _DEFAULT_DATABASE_URL)


@pytest.fixture
def db_pool() -> Iterator[ConnectionPool]:
    database_url = _database_url()
    try:
        with psycopg.connect(database_url, connect_timeout=2) as probe:
            migrate(probe)
    except psycopg.OperationalError:
        pytest.skip(f"Postgres indisponível em {database_url!r} — rode `make up` para testar")
        return

    pool = ConnectionPool(conninfo=database_url, min_size=1, max_size=4, open=True)
    with pool.connection() as conn, conn.cursor() as cur:
        # Isolamento entre testes: cada um parte de agenda/handoffs/kb_chunks vazios
        # (kb_chunks acrescentado pelo R3, para os testes de
        # `test_knowledge_repository.py` não verem trechos de outro teste), mas
        # mantém um serviço válido (FK de appointments.service_id).
        cur.execute("TRUNCATE appointments, handoffs, kb_chunks")
        cur.execute(_SEED_HAIRCUT_SQL)
    try:
        yield pool
    finally:
        pool.close()
