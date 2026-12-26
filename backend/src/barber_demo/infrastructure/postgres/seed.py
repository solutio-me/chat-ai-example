"""Seed idempotente: catálogo de serviços fixo + 1 agendamento já ocupado "amanhã"
(necessário ao eval 4 — "pede um horário já marcado", seção 5 da spec).

Idempotente por construção: serviços são upsert por `id`; o agendamento de exemplo
usa um `id` fixo e também é upsert (via `PostgresAppointmentRepository.add`) — rodar
de novo nunca duplica nada, é o que sustenta `make seed` e `make reset-demo`.

Uso como script: `uv run python -m barber_demo.infrastructure.postgres.seed`
(lê `DATABASE_URL`/`NOW`/`BUSINESS_TZ` de `Settings.from_env()`).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from psycopg_pool import ConnectionPool

from barber_demo.domain.appointment import Appointment, AppointmentStatus
from barber_demo.domain.service import Service
from barber_demo.domain.slot import Slot
from barber_demo.infrastructure.config import Settings, SettingsError
from barber_demo.infrastructure.logging import configure_logging
from barber_demo.infrastructure.postgres.appointment_repository import (
    PostgresAppointmentRepository,
)
from barber_demo.infrastructure.postgres.connection import build_pool

logger = logging.getLogger(__name__)

# Serviços e preços da seção 2 da spec (docs/Demo-agente-whatsapp-spec-2026-12.md):
# corte US$ 25 (30 min); barba US$ 15 (20 min); corte + barba US$ 35 (45 min).
SEED_SERVICES: tuple[Service, ...] = (
    Service(id="haircut", name="Haircut", price_cents=2500, duration=timedelta(minutes=30)),
    Service(id="beard_trim", name="Beard trim", price_cents=1500, duration=timedelta(minutes=20)),
    Service(
        id="haircut_beard_trim",
        name="Haircut + beard trim",
        price_cents=3500,
        duration=timedelta(minutes=45),
    ),
)

# id fixo: rodar o seed de novo faz upsert deste MESMO agendamento, nunca cria outro.
SEEDED_BUSY_APPOINTMENT_ID = "seed-busy-tomorrow"
_SEEDED_BUSY_CUSTOMER_NAME = "Jamie Demo"
_SEEDED_BUSY_HOUR = 14  # 14:00 local (BUSINESS_TZ) — distinto das 15:00 do fluxo da seção 3.
_SEEDED_BUSY_SERVICE_ID = "haircut"


def seed_services(pool: ConnectionPool, services: tuple[Service, ...] = SEED_SERVICES) -> None:
    """Upsert do catálogo fixo de serviços. `ServiceCatalog` (application/ports.py) é
    só leitura, de propósito — escrever o catálogo é tarefa deste seed, não do port.
    """
    with pool.connection() as conn, conn.cursor() as cur:
        for service in services:
            cur.execute(
                """
                INSERT INTO services (id, name, price_cents, duration_minutes)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name,
                    price_cents = EXCLUDED.price_cents,
                    duration_minutes = EXCLUDED.duration_minutes
                """,
                (
                    service.id,
                    service.name,
                    service.price_cents,
                    int(service.duration.total_seconds() // 60),
                ),
            )


def _resolve_now(settings: Settings, tz: ZoneInfo) -> datetime:
    if settings.now_override is not None:
        return datetime.fromisoformat(settings.now_override).astimezone(tz)
    return datetime.now(tz)


def seed_busy_tomorrow_appointment(pool: ConnectionPool, settings: Settings) -> Appointment:
    """Marca `SEEDED_BUSY_APPOINTMENT_ID` às `_SEEDED_BUSY_HOUR`h de "amanhã" (um dia
    depois de `NOW`, no fuso `BUSINESS_TZ`) — o horário que o eval 4 tenta marcar de
    novo e deve encontrar ocupado.
    """
    tz = ZoneInfo(settings.business_tz)
    tomorrow = (_resolve_now(settings, tz) + timedelta(days=1)).date()
    start_at = datetime(
        tomorrow.year, tomorrow.month, tomorrow.day, _SEEDED_BUSY_HOUR, 0, tzinfo=tz
    )
    service = next(s for s in SEED_SERVICES if s.id == _SEEDED_BUSY_SERVICE_ID)
    appointment = Appointment(
        id=SEEDED_BUSY_APPOINTMENT_ID,
        customer_name=_SEEDED_BUSY_CUSTOMER_NAME,
        service_id=service.id,
        slot=Slot(start_at=start_at, end_at=start_at + service.duration),
        status=AppointmentStatus.BOOKED,
    )
    PostgresAppointmentRepository(pool).add(appointment)
    return appointment


def main() -> None:
    configure_logging()
    try:
        settings = Settings.from_env()
    except SettingsError as exc:
        raise SystemExit(str(exc)) from exc
    if settings.database_url is None:
        raise SystemExit("DATABASE_URL não definida no ambiente (.env).")

    pool = build_pool(settings.database_url, min_size=1, max_size=2)
    try:
        seed_services(pool)
        busy = seed_busy_tomorrow_appointment(pool, settings)
    finally:
        pool.close()

    logger.info(
        "seed concluído",
        extra={
            "fields": {
                "services": len(SEED_SERVICES),
                "busy_appointment_start_at": busy.slot.start_at.isoformat(),
            }
        },
    )


if __name__ == "__main__":
    main()
