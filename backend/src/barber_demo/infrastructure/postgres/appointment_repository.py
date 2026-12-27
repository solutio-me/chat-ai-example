"""Adaptador Postgres do port `AppointmentRepository` (`application/ports.py`)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

import psycopg
from psycopg_pool import ConnectionPool

from barber_demo.application.exceptions import AppointmentConflictError
from barber_demo.domain.appointment import Appointment, AppointmentStatus
from barber_demo.domain.slot import Slot

_SELECT_COLUMNS = "id, customer_name, service_id, start_at, end_at, status"

_MAX_ADD_ATTEMPTS = 3
_RETRYABLE_ERRORS = (psycopg.errors.ExclusionViolation, psycopg.errors.DeadlockDetected)


class PostgresAppointmentRepository:
    """Implementa `AppointmentRepository` sobre a tabela `appointments`.

    `add()` é um upsert por `id`: é assim que o caso de uso persiste a cópia que
    `Appointment.with_status()` devolve (ex.: cancelar) — o port não tem um método de
    atualização separado, então `add()` cumpre os dois papéis (inserir e atualizar) em
    toda implementação deste port, não só nesta. `cancelled` é terminal: o `WHERE` do
    `ON CONFLICT` recusa qualquer upsert sobre um id já cancelado, para uma cópia
    antiga e ainda "booked" (escrita concorrente, de antes do cancelamento) não
    reviver silenciosamente um agendamento já cancelado.

    A garantia final de "nunca dois no mesmo horário" é da constraint `EXCLUDE USING
    gist` da migration `001_core.sql`, não deste código: `add()` só traduz a violação
    dela (`psycopg.errors.ExclusionViolation`) em `AppointmentConflictError` para o
    caso de uso decidir o que responder ao cliente (ex.: horários alternativos).

    Sob concorrência real, inserir contra essa constraint pode falhar de forma
    transitória, não só por conflito de verdade: o Postgres espera por outras
    transações concorrentes que disputam a mesma faixa antes de decidir, o que pode
    terminar em deadlock entre elas (`DeadlockDetected`) ou nas duas perdendo a
    mesma corrida (`ExclusionViolation` para ambas, mesmo com o horário livre).
    `add()` reage tentando de novo (até `_MAX_ADD_ATTEMPTS` vezes) antes de concluir
    que o conflito é real.
    """

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def add(self, appointment: Appointment) -> None:
        last_error: psycopg.Error | None = None
        for _attempt in range(_MAX_ADD_ATTEMPTS):
            try:
                with self._pool.connection() as conn, conn.cursor() as cur:
                    cur.execute(
                        f"""
                        INSERT INTO appointments ({_SELECT_COLUMNS})
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (id) DO UPDATE SET
                            customer_name = EXCLUDED.customer_name,
                            service_id = EXCLUDED.service_id,
                            start_at = EXCLUDED.start_at,
                            end_at = EXCLUDED.end_at,
                            status = EXCLUDED.status
                        WHERE appointments.status <> 'cancelled'
                        """,
                        (
                            appointment.id,
                            appointment.customer_name,
                            appointment.service_id,
                            appointment.slot.start_at,
                            appointment.slot.end_at,
                            appointment.status.value,
                        ),
                    )
                return
            except _RETRYABLE_ERRORS as exc:
                last_error = exc
        assert last_error is not None
        slot = appointment.slot
        raise AppointmentConflictError(
            f"horário de {slot.start_at.isoformat()} a {slot.end_at.isoformat()} "
            "já está ocupado"
        ) from last_error

    def get(self, appointment_id: str) -> Appointment | None:
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {_SELECT_COLUMNS} FROM appointments WHERE id = %s",
                (appointment_id,),
            )
            row = cur.fetchone()
        return _to_appointment(row) if row is not None else None

    def find_overlapping(self, slot: Slot) -> Sequence[Appointment]:
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT {_SELECT_COLUMNS} FROM appointments
                WHERE status = 'booked'
                  AND tstzrange(start_at, end_at) && tstzrange(%s, %s)
                ORDER BY start_at
                """,
                (slot.start_at, slot.end_at),
            )
            rows = cur.fetchall()
        return [_to_appointment(row) for row in rows]

    def list_for_customer(self, customer_name: str) -> Sequence[Appointment]:
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {_SELECT_COLUMNS} FROM appointments "
                "WHERE customer_name = %s ORDER BY start_at",
                (customer_name,),
            )
            rows = cur.fetchall()
        return [_to_appointment(row) for row in rows]

    def list_all(self) -> Sequence[Appointment]:
        """Todos os agendamentos, em qualquer status (painel da equipe, H1)."""
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {_SELECT_COLUMNS} FROM appointments ORDER BY start_at")
            rows = cur.fetchall()
        return [_to_appointment(row) for row in rows]


def _to_appointment(row: tuple[str, str, str, datetime, datetime, str]) -> Appointment:
    appointment_id, customer_name, service_id, start_at, end_at, status = row
    return Appointment(
        id=appointment_id,
        customer_name=customer_name,
        service_id=service_id,
        slot=Slot(start_at=start_at, end_at=end_at),
        status=AppointmentStatus(status),
    )
