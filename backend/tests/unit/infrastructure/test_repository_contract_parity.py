"""Prova, sem precisar de Postgres, que os adaptadores em memória do B1/B2 e os
adaptadores Postgres do B3 (`tests/integration/postgres/test_*.py`) satisfazem a
MESMA suíte de comportamento (`tests/contract/`). Roda em todo `make test`, não só
quando o banco está de pé — é o que fecha, de fato, o critério de aceite "paridade de
comportamento com o repositório em memória do B1".
"""

from __future__ import annotations

from barber_demo.infrastructure.handoff_repository import InMemoryHandoffRepository
from barber_demo.infrastructure.scheduling.in_memory_appointment_repository import (
    InMemoryAppointmentRepository,
)
from contract.appointment_repository_contract import assert_appointment_repository_contract
from contract.handoff_repository_contract import assert_handoff_repository_contract


def test_in_memory_appointment_repository_satisfies_the_contract() -> None:
    assert_appointment_repository_contract(InMemoryAppointmentRepository())


def test_in_memory_handoff_repository_satisfies_the_contract() -> None:
    assert_handoff_repository_contract(InMemoryHandoffRepository())
