"""Testes de integração do runner de migrations: idempotência e a constraint que
garante "nunca dois no mesmo horário" direto no banco (sem passar pela aplicação).
"""

from __future__ import annotations

import psycopg
import pytest
from psycopg_pool import ConnectionPool

from barber_demo.infrastructure.postgres.migrations import migrate, pending_migrations

pytestmark = pytest.mark.integration


def test_migrate_is_idempotent(db_pool: ConnectionPool) -> None:
    expected_versions = [path.name for path in pending_migrations()]

    # A fixture (conftest) já rodou `migrate()` uma vez antes deste teste começar;
    # as duas chamadas abaixo não deveriam ter mais nada pendente.
    with db_pool.connection() as conn:
        first_run = migrate(conn)
        second_run = migrate(conn)
    assert first_run == []
    assert second_run == []

    with db_pool.connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT version FROM schema_migrations ORDER BY version")
        applied = [row[0] for row in cur.fetchall()]
    assert applied == expected_versions


def test_overlapping_insert_rejected_by_database_constraint(db_pool: ConnectionPool) -> None:
    """A rejeição é do BANCO, não de código da aplicação: insere direto por SQL, sem
    passar pelo `PostgresAppointmentRepository`.
    """
    with db_pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO appointments "
                "(id, customer_name, service_id, start_at, end_at, status) "
                "VALUES ('raw-1', 'Alex Demo', 'haircut', "
                "'2026-06-19T15:00:00+00', '2026-06-19T15:30:00+00', 'booked')"
            )
        with pytest.raises(psycopg.errors.ExclusionViolation), conn.cursor() as cur:
            cur.execute(
                "INSERT INTO appointments "
                "(id, customer_name, service_id, start_at, end_at, status) "
                "VALUES ('raw-2', 'Jamie Demo', 'haircut', "
                "'2026-06-19T15:15:00+00', '2026-06-19T15:45:00+00', 'booked')"
            )
        conn.rollback()
