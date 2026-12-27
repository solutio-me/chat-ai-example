"""Testes de `ToolRegistry.call` para `get_free_slots` e `book_appointment` (ticket
G3): cada ferramenta devolve os resultados do contrato (`docs/arquitetura-demo.md`
§4.2), nunca uma exceção, e `customer_name` vem sempre de `ToolContext`, nunca de
`arguments` (correção da revisão do Revisor Python).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from barber_demo.application.handoff import HandOffToHuman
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
    raise_on_record: bool = False

    def record(self, appointment_id: str, session_id: str) -> None:
        if self.raise_on_record:
            raise RuntimeError("boom")
        self.owners.setdefault(appointment_id, session_id)

    def session_id_for(self, appointment_id: str) -> str | None:
        return self.owners.get(appointment_id)

_TZ = ZoneInfo("America/Phoenix")
_NOW = datetime(2026, 6, 18, 13, 0, tzinfo=_TZ)  # fixture de docs/arquitetura-demo.md §4.2
_FRIDAY = "2026-06-19"  # "tomorrow", dia útil


class _FixedClock:
    def now(self) -> datetime:
        return _NOW


class _NullPublisher:
    def publish(self, session_id: str, event: object) -> None:  # pragma: no cover
        raise AssertionError("book_appointment/get_free_slots não devem publicar eventos")


def _registry(
    repository: InMemoryAppointmentRepository | None = None,
    appointment_id: str = "appointment-1",
    appointment_ownership: _InMemoryAppointmentOwnership | None = None,
) -> ToolRegistry:
    catalog = InMemoryServiceCatalog()
    repo = repository if repository is not None else InMemoryAppointmentRepository()
    clock = _FixedClock()
    calendar = BusinessCalendar(tz=_TZ)
    return ToolRegistry(
        get_free_slots=GetFreeSlots(
            catalog=catalog, repository=repo, clock=clock, calendar=calendar
        ),
        book_appointment=BookAppointment(
            catalog=catalog,
            repository=repo,
            clock=clock,
            calendar=calendar,
            id_generator=lambda: appointment_id,
        ),
        cancel_appointment=CancelAppointment(repository=repo, clock=clock),
        handoff_to_human=HandOffToHuman(
            repository=InMemoryHandoffRepository(), publisher=_NullPublisher(), clock=clock
        ),
        appointment_ownership=appointment_ownership or _InMemoryAppointmentOwnership(),
    )


_CONTEXT = ToolContext(session_id="session-1", customer_name="Alex Demo")
_BOOK_ARGS = {"service_id": "haircut", "requested_at": f"{_FRIDAY}T15:00:00-07:00"}


def test_get_free_slots_returns_contract_shape() -> None:
    result = _registry().call(
        "get_free_slots", {"date": _FRIDAY, "service_id": "haircut"}, context=_CONTEXT
    )

    assert result.ok is True
    assert result.data["service_id"] == "haircut"
    assert result.data["date"] == _FRIDAY
    assert "15:00" in result.data["slots"]
    assert all(isinstance(slot, str) for slot in result.data["slots"])


def test_get_free_slots_does_not_need_a_session_identity() -> None:
    """Único dos 4 que funciona sem `customer_name` na sessão — é leitura pura, sem
    dono (ver docstring de `ToolContext`)."""
    result = _registry().call(
        "get_free_slots",
        {"date": _FRIDAY, "service_id": "haircut"},
        context=ToolContext(session_id="session-1"),
    )

    assert result.ok is True


def test_get_free_slots_never_leaks_a_customer_name() -> None:
    repository = InMemoryAppointmentRepository()
    registry = _registry(repository=repository)
    registry.call("book_appointment", _BOOK_ARGS, context=_CONTEXT)

    result = registry.call(
        "get_free_slots", {"date": _FRIDAY, "service_id": "haircut"}, context=_CONTEXT
    )

    assert "Alex Demo" not in str(result.data)


def test_get_free_slots_rejects_unknown_service_without_raising() -> None:
    result = _registry().call(
        "get_free_slots", {"date": _FRIDAY, "service_id": "massage"}, context=_CONTEXT
    )

    assert result.ok is False
    assert result.error == "unknown_service"
    assert result.data["error"] == "unknown_service"


def test_get_free_slots_rejects_malformed_date_without_raising() -> None:
    result = _registry().call(
        "get_free_slots", {"date": "not-a-date", "service_id": "haircut"}, context=_CONTEXT
    )

    assert result.ok is False
    assert result.error == "invalid_date"


def test_book_appointment_returns_confirmation_matching_the_appointment_card() -> None:
    result = _registry().call("book_appointment", _BOOK_ARGS, context=_CONTEXT)

    assert result.ok is True
    assert result.data["status"] == "booked"
    confirmation = result.data["confirmation"]
    assert confirmation == {
        "confirmation_id": "appointment-1",
        "customer_name": "Alex Demo",
        "service": "Haircut",
        "start_at": "2026-06-19T15:00:00-07:00",
        "end_at": "2026-06-19T15:30:00-07:00",
        "price_usd": 25,
        "status": "booked",
    }


def test_book_appointment_uses_the_session_identity_not_a_model_supplied_name() -> None:
    """Mesmo que um provider envie `customer_name` nos argumentos (o schema não
    oferece esse parâmetro, ver `test_tool_schemas.py`), o registro usa só
    `ToolContext.customer_name` — é a correção bloqueante da revisão do Revisor
    Python: sem isso, um prompt injetado podia "batizar" a reserva com o nome de
    outra pessoa e depois cancelar um agendamento alheio sob aquele nome."""
    result = _registry().call(
        "book_appointment",
        {**_BOOK_ARGS, "customer_name": "Someone Else"},
        context=_CONTEXT,
    )

    assert result.ok is True
    assert result.data["confirmation"]["customer_name"] == "Alex Demo"


def test_book_appointment_accepts_naive_time_using_the_business_timezone() -> None:
    result = _registry().call(
        "book_appointment",
        {"service_id": "haircut", "requested_at": f"{_FRIDAY}T15:00:00"},
        context=_CONTEXT,
    )

    assert result.ok is True
    assert result.data["confirmation"]["start_at"] == "2026-06-19T15:00:00-07:00"


def test_book_appointment_slot_taken_offers_alternatives() -> None:
    repository = InMemoryAppointmentRepository()
    registry = _registry(repository=repository)

    first = registry.call("book_appointment", _BOOK_ARGS, context=_CONTEXT)
    assert first.ok is True

    second = registry.call(
        "book_appointment",
        _BOOK_ARGS,
        context=ToolContext(session_id="session-2", customer_name="Sam Staff"),
    )

    assert second.ok is False
    assert second.error == "slot_taken"
    assert second.data["status"] == "slot_taken"
    assert len(second.data["alternatives"]) > 0


def test_book_appointment_rejects_unknown_service_without_raising() -> None:
    result = _registry().call(
        "book_appointment",
        {"service_id": "massage", "requested_at": f"{_FRIDAY}T15:00:00-07:00"},
        context=_CONTEXT,
    )

    assert result.ok is False
    assert result.error == "unknown_service"


def test_book_appointment_rejects_malformed_requested_at_without_raising() -> None:
    result = _registry().call(
        "book_appointment",
        {"service_id": "haircut", "requested_at": "tomorrow afternoon"},
        context=_CONTEXT,
    )

    assert result.ok is False
    assert result.error == "invalid_requested_at"


def test_book_appointment_records_the_creating_session_as_the_owner() -> None:
    """Correção de segurança pedida na revisão do G4 (#6): quem prova posse em
    `cancel_appointment` é a sessão que de verdade chamou `book_appointment`, não um
    nome autodeclarado depois."""
    ownership = _InMemoryAppointmentOwnership()
    registry = _registry(appointment_ownership=ownership)

    registry.call("book_appointment", _BOOK_ARGS, context=_CONTEXT)

    assert ownership.session_id_for("appointment-1") == "session-1"


def test_a_failure_recording_ownership_undoes_the_booking_instead_of_leaving_it_unowned() -> (
    None
):
    """Se `AppointmentOwnership.record()` levantar, a reserva NUNCA pode sobreviver
    sem dono — isso cairia de volta (fail-open) na checagem por nome em
    `cancel_appointment` para um agendamento que deveria estar protegido (2º ponto da
    revisão do Revisor Python)."""
    repository = InMemoryAppointmentRepository()
    ownership = _InMemoryAppointmentOwnership(raise_on_record=True)
    registry = _registry(repository=repository, appointment_ownership=ownership)

    result = registry.call("book_appointment", _BOOK_ARGS, context=_CONTEXT)

    assert result.ok is False
    assert result.error == "internal_error"
    stored = repository.get("appointment-1")
    assert stored is not None
    assert stored.status.value == "cancelled"
    assert ownership.session_id_for("appointment-1") is None


def test_book_appointment_asks_for_a_name_when_the_session_has_none_yet() -> None:
    """Sem `customer_name` na sessão (cliente ainda não se identificou), o caso de uso
    recusa com `customer_name_required` — nunca uma exceção; o agente deve perguntar o
    nome antes de tentar de novo."""
    result = _registry().call(
        "book_appointment", _BOOK_ARGS, context=ToolContext(session_id="session-1")
    )

    assert result.ok is False
    assert result.error == "customer_name_required"
