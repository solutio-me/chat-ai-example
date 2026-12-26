"""Adaptador Postgres do port `HandoffRepository` (`application/ports.py`)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from psycopg_pool import ConnectionPool

from barber_demo.domain.handoff import Handoff, HandoffReason, HandoffStatus

_SELECT_COLUMNS = (
    "id, session_id, customer_name, reason, reason_raw, summary, context, created_at, status"
)


class PostgresHandoffRepository:
    """Implementa `HandoffRepository` sobre a tabela `handoffs`.

    `add()` é um upsert por `id`, pelo mesmo motivo do `PostgresAppointmentRepository`:
    é assim que o caso de uso persiste a cópia que `Handoff.resolve()` devolve.
    Evitar duplicatas é regra do caso de uso (B2) via `find_open_for_session`, com
    `session_id` como chave — não `customer_name`, que é texto livre e pode se repetir
    entre sessões diferentes (ver docstring de `Handoff`, `domain/handoff.py`).
    """

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def add(self, handoff: Handoff) -> None:
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO handoffs ({_SELECT_COLUMNS})
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    session_id = EXCLUDED.session_id,
                    customer_name = EXCLUDED.customer_name,
                    reason = EXCLUDED.reason,
                    reason_raw = EXCLUDED.reason_raw,
                    summary = EXCLUDED.summary,
                    context = EXCLUDED.context,
                    created_at = EXCLUDED.created_at,
                    status = EXCLUDED.status
                """,
                (
                    handoff.id,
                    handoff.session_id,
                    handoff.customer_name,
                    handoff.reason.value,
                    handoff.reason_raw,
                    handoff.summary,
                    handoff.context,
                    handoff.created_at,
                    handoff.status.value,
                ),
            )

    def find_open_for_session(self, session_id: str) -> Handoff | None:
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {_SELECT_COLUMNS} FROM handoffs "
                "WHERE session_id = %s AND status = 'open' "
                "ORDER BY created_at DESC LIMIT 1",
                (session_id,),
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


def _to_handoff(row: tuple[str, str, str, str, str, str, str, datetime, str]) -> Handoff:
    (
        handoff_id,
        session_id,
        customer_name,
        reason,
        reason_raw,
        summary,
        context,
        created_at,
        status,
    ) = row
    return Handoff(
        id=handoff_id,
        session_id=session_id,
        customer_name=customer_name,
        reason=HandoffReason(reason),
        reason_raw=reason_raw,
        summary=summary,
        context=context,
        created_at=created_at,
        status=HandoffStatus(status),
    )
