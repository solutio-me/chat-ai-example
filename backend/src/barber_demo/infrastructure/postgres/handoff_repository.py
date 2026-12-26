"""Adaptador Postgres do port `HandoffRepository` (`application/ports.py`)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from psycopg_pool import ConnectionPool

from barber_demo.domain.handoff import Handoff, HandoffReason, HandoffStatus

_SELECT_COLUMNS = "id, customer_name, reason, summary, created_at, status"


class PostgresHandoffRepository:
    """Implementa `HandoffRepository` sobre a tabela `handoffs`.

    `add()` é um upsert por `id`, pelo mesmo motivo do `PostgresAppointmentRepository`:
    é assim que o caso de uso persiste a cópia que `Handoff.resolve()` devolve.
    Evitar duplicatas por cliente é regra do caso de uso (B2) via
    `find_open_for_customer`, não deste adaptador.
    """

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def add(self, handoff: Handoff) -> None:
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO handoffs ({_SELECT_COLUMNS})
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    customer_name = EXCLUDED.customer_name,
                    reason = EXCLUDED.reason,
                    summary = EXCLUDED.summary,
                    created_at = EXCLUDED.created_at,
                    status = EXCLUDED.status
                """,
                (
                    handoff.id,
                    handoff.customer_name,
                    handoff.reason.value,
                    handoff.summary,
                    handoff.created_at,
                    handoff.status.value,
                ),
            )

    def find_open_for_customer(self, customer_name: str) -> Handoff | None:
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {_SELECT_COLUMNS} FROM handoffs "
                "WHERE customer_name = %s AND status = 'open' "
                "ORDER BY created_at DESC LIMIT 1",
                (customer_name,),
            )
            row = cur.fetchone()
        return _to_handoff(row) if row is not None else None

    def list_open(self) -> Sequence[Handoff]:
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {_SELECT_COLUMNS} FROM handoffs WHERE status = 'open' "
                "ORDER BY created_at"
            )
            rows = cur.fetchall()
        return [_to_handoff(row) for row in rows]


def _to_handoff(row: tuple[str, str, str, str, datetime, str]) -> Handoff:
    handoff_id, customer_name, reason, summary, created_at, status = row
    return Handoff(
        id=handoff_id,
        customer_name=customer_name,
        reason=HandoffReason(reason),
        summary=summary,
        created_at=created_at,
        status=HandoffStatus(status),
    )
