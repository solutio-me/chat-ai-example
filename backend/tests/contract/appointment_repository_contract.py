"""Suíte de contrato de `AppointmentRepository` (`application/ports.py`), independente
de adaptador.

Não é um módulo `test_*`: não roda sozinho. Cada adaptador (Postgres, B3; e
`InMemoryAppointmentRepository`, B1) chama `assert_appointment_repository_contract`
com uma instância sua, vazia. Rodar a MESMA suíte contra os dois é a prova de paridade
de comportamento pedida pelo critério de aceite deste ticket (B3) — ver
`tests/unit/infrastructure/test_repository_contract_parity.py` (B1) e
`tests/integration/postgres/test_appointment_repository.py` (B3).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from barber_demo.application.ports import AppointmentRepository
from barber_demo.domain.appointment import Appointment, AppointmentStatus
from barber_demo.domain.slot import Slot

_START = datetime(2026, 6, 19, 15, 0, tzinfo=UTC)
_DURATION = timedelta(minutes=30)


def _appointment(
    appointment_id: str,
    *,
    customer_name: str = "Alex Demo",
    service_id: str = "haircut",
    start_at: datetime = _START,
    duration: timedelta = _DURATION,
    status: AppointmentStatus = AppointmentStatus.BOOKED,
) -> Appointment:
    return Appointment(
        id=appointment_id,
        customer_name=customer_name,
        service_id=service_id,
        slot=Slot(start_at=start_at, end_at=start_at + duration),
        status=status,
    )


def assert_appointment_repository_contract(repo: AppointmentRepository) -> None:
    """Assume `repo` vazio (sem agendamentos). Deixa `repo` sujo ao final.

    NÃO cobre rejeição de horário sobreposto em `add()`: por `ports.py`, "a regra de
    não sobrepor horários é do caso de uso (B1) usando find_overlapping, não deste
    port" — e de fato `InMemoryAppointmentRepository` (B1) não valida nada em `add()`.
    Só o adaptador Postgres (B3) impõe isso também na própria escrita, como reforço
    contra corrida entre processos que o `find_overlapping` do caso de uso sozinho não
    fecha; esse comportamento extra é testado à parte, só para Postgres, em
    `tests/integration/postgres/test_appointment_repository.py`.
    """

    # get() de id desconhecido não existe.
    assert repo.get("does-not-exist") is None

    # add() + get(): round-trip de todos os campos.
    first = _appointment("contract-1", customer_name="Alex Demo")
    repo.add(first)
    fetched = repo.get("contract-1")
    assert fetched is not None
    assert fetched.customer_name == "Alex Demo"
    assert fetched.service_id == "haircut"
    assert fetched.slot.start_at == _START
    assert fetched.slot.end_at == _START + _DURATION
    assert fetched.status is AppointmentStatus.BOOKED

    # find_overlapping(): estrutural, só olha o intervalo (e só status booked).
    overlapping_slot = Slot(
        start_at=_START + timedelta(minutes=15), end_at=_START + timedelta(minutes=45)
    )
    assert [a.id for a in repo.find_overlapping(overlapping_slot)] == ["contract-1"]

    disjoint_slot = Slot(start_at=_START + _DURATION, end_at=_START + _DURATION * 2)
    assert list(repo.find_overlapping(disjoint_slot)) == []

    # list_for_customer(): só os agendamentos daquele cliente.
    second = _appointment(
        "contract-2", customer_name="Jamie Demo", start_at=_START + timedelta(hours=2)
    )
    repo.add(second)
    assert [a.id for a in repo.list_for_customer("Alex Demo")] == ["contract-1"]
    assert [a.id for a in repo.list_for_customer("Jamie Demo")] == ["contract-2"]
    assert list(repo.list_for_customer("Nobody")) == []

    # list_all(): todos os agendamentos, de qualquer cliente (painel da equipe, H1).
    # Ordenação por start_at é responsabilidade de quem lê (H1 ordena de novo na rota),
    # não deste port — só confere que os dois IDs aparecem.
    assert {a.id for a in repo.list_all()} == {"contract-1", "contract-2"}

    # add() é upsert por id: é assim que Appointment.with_status() é persistido.
    cancelled = first.with_status(AppointmentStatus.CANCELLED)
    repo.add(cancelled)
    refetched = repo.get("contract-1")
    assert refetched is not None
    assert refetched.status is AppointmentStatus.CANCELLED
    # Um agendamento cancelado libera o horário: não aparece mais como overlapping.
    assert list(repo.find_overlapping(overlapping_slot)) == []
