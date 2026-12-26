"""Adaptador Postgres do port `ServiceCatalog` (`application/ports.py`).

Só leitura — o port não tem método de escrita de propósito (o catálogo é fixo); quem
carrega a tabela `services` é `seed.py`, direto por SQL, não por este adaptador.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta

from psycopg_pool import ConnectionPool

from barber_demo.domain.service import Service

_SELECT_COLUMNS = "id, name, price_cents, duration_minutes"


class PostgresServiceCatalog:
    """Implementa `ServiceCatalog` lendo a tabela `services` (migration `001_core.sql`)."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def get(self, service_id: str) -> Service | None:
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {_SELECT_COLUMNS} FROM services WHERE id = %s", (service_id,))
            row = cur.fetchone()
        return _to_service(row) if row is not None else None

    def list_all(self) -> Sequence[Service]:
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {_SELECT_COLUMNS} FROM services ORDER BY id")
            rows = cur.fetchall()
        return [_to_service(row) for row in rows]


def _to_service(row: tuple[str, str, int, int]) -> Service:
    service_id, name, price_cents, duration_minutes = row
    return Service(
        id=service_id,
        name=name,
        price_cents=price_cents,
        duration=timedelta(minutes=duration_minutes),
    )
