"""Testes de integração de `PostgresAppointmentRepository` contra um Postgres real."""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta

import pytest
from psycopg_pool import ConnectionPool

from barber_demo.application.exceptions import AppointmentConflictError
from barber_demo.domain.appointment import Appointment, AppointmentStatus
from barber_demo.domain.slot import Slot
from barber_demo.infrastructure.postgres.appointment_repository import (
    PostgresAppointmentRepository,
)
from contract.appointment_repository_contract import assert_appointment_repository_contract

pytestmark = pytest.mark.integration


def test_contract(db_pool: ConnectionPool) -> None:
    """Mesma suíte de comportamento que `InMemoryAppointmentRepository` (B1) também
    satisfaz — ver `tests/contract/appointment_repository_contract.py` e
    `tests/unit/infrastructure/test_repository_contract_parity.py`.
    """
    assert_appointment_repository_contract(PostgresAppointmentRepository(db_pool))


def test_add_rejects_overlapping_booked_slot(db_pool: ConnectionPool) -> None:
    """Só do Postgres (não está na suíte de contrato compartilhada): `add()` recusa um
    slot que colide com outro ainda `booked`, traduzindo a `ExclusionViolation` da
    constraint em `AppointmentConflictError` — reforço que `InMemoryAppointmentRepository`
    (B1) não precisa ter, porque só o Postgres corre risco de corrida entre processos.
    """
    repo = PostgresAppointmentRepository(db_pool)
    start_at = datetime(2026, 6, 21, 15, 0, tzinfo=UTC)
    booked = Appointment(
        id="booked-1",
        customer_name="Alex Demo",
        service_id="haircut",
        slot=Slot(start_at=start_at, end_at=start_at + timedelta(minutes=30)),
    )
    repo.add(booked)

    conflicting = Appointment(
        id="conflicting-1",
        customer_name="Jamie Demo",
        service_id="haircut",
        slot=Slot(
            start_at=start_at + timedelta(minutes=10),
            end_at=start_at + timedelta(minutes=40),
        ),
    )
    with pytest.raises(AppointmentConflictError):
        repo.add(conflicting)
    assert repo.get("conflicting-1") is None


def test_concurrent_booking_only_one_wins(db_pool: ConnectionPool) -> None:
    """Duas 'sessões' (threads, cada uma com sua própria conexão do pool) tentam
    marcar o MESMO horário ao mesmo tempo, em várias rodadas: a constraint do banco
    garante que só uma vence — a corrida que um `find_overlapping()` prévio, sozinho,
    não fecharia. Repete por 30 rodadas (não só uma): foi assim que o QA achou dois
    defeitos (D1: `DeadlockDetected` vazando de `add()`; D2: as duas perdendo com o
    horário livre) que uma única rodada raramente expõe — o retry de `add()` contra
    esses dois erros transitórios (ver docstring do adaptador) é o que corrige os dois.
    """
    repo = PostgresAppointmentRepository(db_pool)
    base_start = datetime(2026, 6, 20, 15, 0, tzinfo=UTC)

    for round_index in range(30):
        start_at = base_start + timedelta(days=round_index)
        end_at = start_at + timedelta(minutes=30)
        results = _race_for_slot(repo, round_index, start_at, end_at)
        assert sorted(results) == ["booked", "conflict"], f"rodada {round_index}: {results}"


def _race_for_slot(
    repo: PostgresAppointmentRepository,
    round_index: int,
    start_at: datetime,
    end_at: datetime,
) -> list[str]:
    """Duas threads disputando o mesmo slot, largando juntas via `Barrier`. Função à
    parte (não um closure dentro do `for`) para cada rodada ter suas próprias
    variáveis — um closure por rodada reaproveitaria a mesma célula de `round_index`.
    """
    barrier = threading.Barrier(2)
    results: list[str] = []
    results_lock = threading.Lock()

    def attempt(customer_name: str) -> None:
        appointment = Appointment(
            id=f"concurrent-{round_index}-{customer_name}",
            customer_name=customer_name,
            service_id="haircut",
            slot=Slot(start_at=start_at, end_at=end_at),
        )
        barrier.wait()
        try:
            repo.add(appointment)
            outcome = "booked"
        except AppointmentConflictError:
            outcome = "conflict"
        with results_lock:
            results.append(outcome)

    threads = [threading.Thread(target=attempt, args=(name,)) for name in ("alice", "bob")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def test_add_cannot_revive_a_cancelled_appointment(db_pool: ConnectionPool) -> None:
    """Regressão do QA (#17, D3): `cancelled` é terminal. Uma escrita tardia com a
    cópia antiga, ainda `booked`, do mesmo id (uma requisição concorrente que não via
    o cancelamento ainda) não pode reviver silenciosamente um agendamento já
    cancelado — o `WHERE appointments.status <> 'cancelled'` do upsert em `add()`
    recusa essa escrita em vez de aplicá-la.
    """
    repo = PostgresAppointmentRepository(db_pool)
    start_at = datetime(2026, 6, 22, 15, 0, tzinfo=UTC)
    original = Appointment(
        id="cancel-race-1",
        customer_name="Alex Demo",
        service_id="haircut",
        slot=Slot(start_at=start_at, end_at=start_at + timedelta(minutes=30)),
    )
    repo.add(original)
    repo.add(original.with_status(AppointmentStatus.CANCELLED))

    # Escrita tardia (concorrente) com a cópia antiga, ainda "booked".
    repo.add(original)

    refetched = repo.get("cancel-race-1")
    assert refetched is not None
    assert refetched.status is AppointmentStatus.CANCELLED
