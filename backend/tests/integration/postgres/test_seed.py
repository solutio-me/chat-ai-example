"""Teste de integração do seed: rodar duas vezes não duplica nada (idempotência)."""

from __future__ import annotations

import pytest
from psycopg_pool import ConnectionPool

from barber_demo.domain.scheduling.catalog import BARBER_HOUSE_SERVICES
from barber_demo.infrastructure.config import Settings
from barber_demo.infrastructure.postgres.seed import (
    SEEDED_BUSY_APPOINTMENT_ID,
    seed_busy_tomorrow_appointment,
    seed_services,
)

pytestmark = pytest.mark.integration


def test_seed_is_idempotent(db_pool: ConnectionPool) -> None:
    settings = Settings.from_env({"BUSINESS_TZ": "America/Phoenix"})

    seed_services(db_pool)
    first = seed_busy_tomorrow_appointment(db_pool, settings)
    seed_services(db_pool)
    second = seed_busy_tomorrow_appointment(db_pool, settings)

    assert first.id == second.id == SEEDED_BUSY_APPOINTMENT_ID
    assert first.slot == second.slot

    with db_pool.connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM services")
        row = cur.fetchone()
        assert row is not None
        (services_count,) = row
        cur.execute(
            "SELECT count(*) FROM appointments WHERE id = %s", (SEEDED_BUSY_APPOINTMENT_ID,)
        )
        row = cur.fetchone()
        assert row is not None
        (busy_count,) = row

    assert services_count == len(BARBER_HOUSE_SERVICES)
    assert busy_count == 1
