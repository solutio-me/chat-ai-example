"""Testes de `ScriptedAgent` isolados de HTTP: roteiro posicional por sessão, sessões
independentes e o fallback depois do 5º passo. O fluxo golden completo (bater com os
fixtures) é coberto por `test_chat.py`, que já exercita este agente via `/chat`.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from barber_demo.application.events import (
    AppointmentEvent,
    DoneEvent,
    ErrorEvent,
    HandoffEvent,
    TokenEvent,
    ToolEvent,
    TypingEvent,
)
from barber_demo.domain.scheduling.business_calendar import BusinessCalendar
from barber_demo.infrastructure.handoff_repository import InMemoryHandoffRepository
from barber_demo.infrastructure.scheduling.in_memory_appointment_repository import (
    InMemoryAppointmentRepository,
)
from barber_demo.infrastructure.scheduling.in_memory_service_catalog import (
    InMemoryServiceCatalog,
)
from barber_demo.interfaces.http.scripted_agent import ScriptedAgent

_PHOENIX = ZoneInfo("America/Phoenix")


class _FixedClock:
    def __init__(self, value: datetime) -> None:
        self._value = value

    def now(self) -> datetime:
        return self._value


def _agent() -> ScriptedAgent:
    return ScriptedAgent(
        appointment_repo=InMemoryAppointmentRepository(),
        handoff_repo=InMemoryHandoffRepository(),
        service_catalog=InMemoryServiceCatalog(),
        clock=_FixedClock(datetime(2026, 6, 18, 13, 0, 0, tzinfo=_PHOENIX)),
        calendar=BusinessCalendar(tz=_PHOENIX),
    )


def test_respond_ignores_message_content_the_script_is_positional() -> None:
    agent = _agent()

    events_a = list(agent.respond("s1", "whatever the operator actually types"))
    agent_b = _agent()
    events_b = list(agent_b.respond("s1", "a completely different sentence"))

    assert [type(e) for e in events_a] == [type(e) for e in events_b]
    assert any(isinstance(e, TokenEvent) for e in events_a)


def test_each_session_restarts_the_script_from_turn_1() -> None:
    agent = _agent()
    list(agent.respond("session-a", "hi"))  # turno 1 da sessão A

    events = list(agent.respond("session-b", "hi"))  # turno 1 (não 2!) da sessão B

    assert not any(isinstance(e, ToolEvent) for e in events), "turno 1 não usa ferramenta"
    assert isinstance(events[0], TypingEvent)
    assert isinstance(events[-1], DoneEvent)


def test_turn_6_and_beyond_falls_back_without_tools() -> None:
    agent = _agent()
    for _ in range(5):
        list(agent.respond("s1", "message"))

    events = list(agent.respond("s1", "message"))
    events_again = list(agent.respond("s1", "message"))

    for turn_events in (events, events_again):
        assert isinstance(turn_events[0], TypingEvent)
        assert not any(
            isinstance(e, (ToolEvent, AppointmentEvent, HandoffEvent)) for e in turn_events
        )
        assert isinstance(turn_events[-1], DoneEvent)


def test_turn_3_books_for_real_and_turn_4_reuses_the_learned_customer_name() -> None:
    agent = _agent()
    list(agent.respond("s1", "1"))
    list(agent.respond("s1", "2"))
    booking_events = list(agent.respond("s1", "3"))
    handoff_events = list(agent.respond("s1", "4"))

    appointment_events = [e for e in booking_events if isinstance(e, AppointmentEvent)]
    assert len(appointment_events) == 1
    assert appointment_events[0].card["confirmation_id"] == "apt_0001"
    assert appointment_events[0].card["customer_name"] == "Alex Demo"

    handoff_card_events = [e for e in handoff_events if isinstance(e, HandoffEvent)]
    assert len(handoff_card_events) == 1
    assert handoff_card_events[0].card["handoff_id"] == "ho_0001"
    assert handoff_card_events[0].card["customer_name"] == "Alex Demo"
    assert handoff_card_events[0].card["created_at"] == "2026-06-18T13:00:05-07:00"


def test_booking_twice_in_two_sessions_for_the_same_slot_surfaces_a_graceful_error() -> None:
    # Não é um cenário dos fixtures golden (cada sessão lá é independente/isolada), mas
    # o agente nunca pode derrubar o stream: o segundo `book_appointment` real bate no
    # mesmo horário já ocupado pela primeira sessão (SlotTaken) e precisa virar `error`,
    # nunca uma exceção escapando de `respond()`.
    agent = _agent()
    list(agent.respond("session-a", "1"))
    list(agent.respond("session-a", "2"))
    list(agent.respond("session-a", "3"))  # reserva o horário de verdade

    list(agent.respond("session-b", "1"))
    list(agent.respond("session-b", "2"))
    agent_b_events = list(agent.respond("session-b", "3"))

    assert not any(isinstance(e, AppointmentEvent) for e in agent_b_events)
    assert isinstance(agent_b_events[-1], ErrorEvent)
