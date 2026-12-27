"""Testes de defesa de `ToolRegistry.call` (ticket G3): nenhuma exceção escapa para o
chamador, nem por nome de ferramenta desconhecido, nem por argumento do tipo errado,
nem por um bug interno de um caso de uso.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast
from zoneinfo import ZoneInfo

import pytest

from barber_demo.application.handoff import HandOffToHuman
from barber_demo.application.llm import ToolResult
from barber_demo.application.scheduling import BookAppointment, CancelAppointment, GetFreeSlots
from barber_demo.application.tools import ToolContext, ToolRegistry
from barber_demo.domain.scheduling import BusinessCalendar
from barber_demo.infrastructure.handoff_repository import InMemoryHandoffRepository
from barber_demo.infrastructure.scheduling import (
    InMemoryAppointmentRepository,
    InMemoryServiceCatalog,
)


@dataclass(slots=True)
class _InMemoryAppointmentOwnership:
    """Fake de `AppointmentOwnership` (`application/ports.py`), em memória."""

    owners: dict[str, str] = field(default_factory=dict)

    def record(self, appointment_id: str, session_id: str) -> None:
        self.owners.setdefault(appointment_id, session_id)

    def session_id_for(self, appointment_id: str) -> str | None:
        return self.owners.get(appointment_id)

_NOW = datetime(2026, 6, 18, 13, 0, tzinfo=UTC)
_CONTEXT = ToolContext(session_id="session-1", customer_name="Alex Demo")


class _FixedClock:
    def now(self) -> datetime:
        return _NOW


class _NullPublisher:
    def publish(self, session_id: str, event: object) -> None:
        pass


class _BrokenGetFreeSlots:
    """Simula um bug interno de um caso de uso: levanta em vez de devolver um
    resultado tipado."""

    def execute(self, requested_date: object, service_id: str) -> object:
        raise RuntimeError("boom")


def _registry(get_free_slots: GetFreeSlots | None = None) -> ToolRegistry:
    catalog = InMemoryServiceCatalog()
    repository = InMemoryAppointmentRepository()
    clock = _FixedClock()
    calendar = BusinessCalendar(tz=ZoneInfo("America/Phoenix"))
    return ToolRegistry(
        get_free_slots=get_free_slots
        or GetFreeSlots(catalog=catalog, repository=repository, clock=clock, calendar=calendar),
        book_appointment=BookAppointment(
            catalog=catalog, repository=repository, clock=clock, calendar=calendar
        ),
        cancel_appointment=CancelAppointment(repository=repository, clock=clock),
        handoff_to_human=HandOffToHuman(
            repository=InMemoryHandoffRepository(), publisher=_NullPublisher(), clock=clock
        ),
        appointment_ownership=_InMemoryAppointmentOwnership(),
    )


def test_unknown_tool_name_never_raises() -> None:
    result = _registry().call("delete_all_appointments", {}, context=_CONTEXT)

    assert isinstance(result, ToolResult)
    assert result.ok is False
    assert result.error == "unknown_tool"


@pytest.mark.parametrize(
    ("tool_name", "arguments"),
    [
        ("get_free_slots", {}),
        ("get_free_slots", {"date": 123, "service_id": "haircut"}),
        ("book_appointment", {"service_id": "haircut"}),
        ("book_appointment", {"service_id": 123, "requested_at": "2026-06-19T15:00:00-07:00"}),
        ("cancel_appointment", {}),
        ("cancel_appointment", {"appointment_id": ["not", "a", "string"]}),
        ("handoff_to_human", {"reason": "refund"}),
        ("handoff_to_human", {"reason": 1, "summary": _CONTEXT}),
    ],
)
def test_missing_or_malformed_arguments_never_raise(
    tool_name: str, arguments: dict[str, Any]
) -> None:
    result = _registry().call(tool_name, arguments, context=_CONTEXT)

    assert isinstance(result, ToolResult)
    assert result.ok is False
    assert result.error == "invalid_arguments"
    assert "message" in result.data


def test_an_internal_bug_in_a_use_case_never_escapes_as_an_exception() -> None:
    registry = _registry(get_free_slots=cast(GetFreeSlots, _BrokenGetFreeSlots()))

    result = registry.call(
        "get_free_slots", {"date": "2026-06-19", "service_id": "haircut"}, context=_CONTEXT
    )

    assert result.ok is False
    assert result.error == "internal_error"
    assert "message" in result.data


def test_list_tools_exposes_exactly_the_four_tools() -> None:
    names = {schema.name for schema in _registry().list_tools()}
    assert names == {
        "get_free_slots",
        "book_appointment",
        "cancel_appointment",
        "handoff_to_human",
    }
