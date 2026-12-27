"""Testes de integração do runner de migrations: idempotência e a constraint que
garante "nunca dois no mesmo horário" direto no banco (sem passar pela aplicação).
"""

from __future__ import annotations

import threading

import psycopg
import pytest
from psycopg_pool import ConnectionPool

from barber_demo.infrastructure.postgres.migrations import migrate, pending_migrations

pytestmark = pytest.mark.integration


def test_migrate_is_idempotent(db_pool: ConnectionPool) -> None:
    expected_versions = {path.name for path in pending_migrations()}

    # A fixture (conftest) já rodou `migrate()` uma vez antes deste teste começar;
    # as duas chamadas abaixo não deveriam ter mais nada pendente.
    with db_pool.connection() as conn:
        first_run = migrate(conn)
        second_run = migrate(conn)
    assert first_run == []
    assert second_run == []

    with db_pool.connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT version FROM schema_migrations ORDER BY version")
        applied = {row[0] for row in cur.fetchall()}
    # Subconjunto, não igualdade (revisão do #22, rodada 3): `barber_house` é o
    # Postgres local COMPARTILHADO entre worktrees/branches, e `schema_migrations`
    # não é limpo pela fixture (só `appointments`/`handoffs` via TRUNCATE) — outro
    # ticket pode já ter aplicado, nessa mesma base, uma migration que não existe no
    # diretório `migrations/` desta worktree (ex.: `002_kb.sql`, da feature de KB).
    # Esse teste só garante que as migrations DESTA worktree foram aplicadas; não
    # é dele exigir que a tabela de controle não tenha mais nada, isolado ou não.
    assert expected_versions <= applied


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


def test_migrate_lock_serializes_concurrent_runs(db_pool: ConnectionPool) -> None:
    """Sem o lock consultivo (`pg_advisory_lock`) em `migrate()`, duas chamadas
    concorrentes poderiam ler a migration como pendente antes de qualquer uma
    committar `schema_migrations`, e as duas tentarem inserir a mesma linha (erro de
    chave duplicada). Simula "pendente de novo" apagando o registro de controle, sem
    desfazer o schema (as migrations são idempotentes: `CREATE TABLE/INDEX IF NOT
    EXISTS`) — só para criar a disputa; não verifica o SQL da migration em si.
    """
    with db_pool.connection() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM schema_migrations WHERE version = '001_core.sql'")

    results: list[list[str]] = [[], []]
    errors: list[Exception] = []
    barrier = threading.Barrier(2)

    def run(index: int) -> None:
        barrier.wait()
        try:
            with db_pool.connection() as conn:
                results[index] = migrate(conn)
        except Exception as exc:  # qualquer erro aqui já é o próprio teste falhando
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(i,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    # Só uma das duas chamadas aplicou de fato; a outra, serializada pelo lock, viu a
    # migration já registrada (pela primeira) e não fez nada.
    assert sorted(results) == [[], ["001_core.sql"]]

    with db_pool.connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM schema_migrations WHERE version = '001_core.sql'")
        row = cur.fetchone()
        assert row is not None
        (count,) = row
    assert count == 1
