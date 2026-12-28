"""`ScriptedAgent`: reproduz o fluxo roteirizado da seção 3 da spec (`AGENT_MODE=scripted`,
sem LLM, sem rede, sem chave), executando de verdade os casos de uso de agenda (B1) e
de handoff (B2) — só o TEXTO da resposta é fixo; agendamento e transferência são reais:
escrevem no mesmo repositório que o painel lê, e o evento que este agente emite também
alimenta o barramento do painel (ver "Decisão de publicação" abaixo).

Mesma forma de `AgentService.respond()` (G1, `application/agent/service.py`):
`respond(session_id, message) -> Iterator[AgentEvent]`. Ligado por duck typing em
`interfaces/http/chat.py` (`AgentServiceLike`) — não existe um `Protocol` formal para
isso em `application.ports`, porque `AgentService` ali é um dataclass concreto, não uma
interface; os dois cabem em `chat.py` sem mexer em nada do G1.

O roteiro é POSICIONAL, não por conteúdo da mensagem: a N-ésima mensagem de uma sessão
dispara o N-ésimo passo do fluxo da seção 3 (`contracts/fixtures/chat/01..06`), não o
que o texto diz. É isso que faz a gravação e os 3 reruns do critério de aceite darem
sempre a mesma saída, qualquer texto que o operador de fato digite no demo.

Decisão de publicação (evita duplicar no painel): `HandOffToHuman` (B2) já publica
sozinho no `EventPublisher` que recebe por construção. Aqui ele recebe um publisher
NULO de propósito — `interfaces/http/chat.py` já republica no barramento real todo
`AppointmentEvent`/`HandoffEvent` que `respond()` emite (nos dois modos, scripted e
real, genericamente). Publicar os dois ao mesmo tempo duplicaria o card no painel
(idempotente via upsert no frontend, mas ainda assim errado). Quem reaproveitar esta
classe fora de `chat.py` (ex.: evals) deve injetar o `EventPublisher` de verdade no
lugar do nulo, ou replicar a lógica de republicação de `chat.py`.
"""

from __future__ import annotations

import itertools
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from barber_demo.application.events import (
    AgentEvent,
    AppointmentEvent,
    DoneEvent,
    ErrorEvent,
    HandoffEvent,
    TokenEvent,
    ToolEvent,
    TypingEvent,
)
from barber_demo.application.handoff import HandOffToHuman
from barber_demo.application.ports import (
    AppointmentRepository,
    Clock,
    HandoffRepository,
    ServiceCatalog,
)
from barber_demo.application.scheduling import BookAppointment, Booked, FreeSlotsFound, GetFreeSlots
from barber_demo.domain.scheduling.business_calendar import BusinessCalendar
from barber_demo.interfaces.http.dto import appointment_to_card, handoff_to_card

_SERVICE_ID = "haircut"
_CUSTOMER_NAME = "Alex Demo"

_HANDOFF_CLOCK_OFFSET = timedelta(seconds=5)
"""Literal do fixture golden (`contracts/fixtures/chat/04_refund_handoff.events.json`):
`created_at` do handoff é `NOW` + 5s na narrativa da demo — não é uma fórmula derivada
de nada, é o número exato que o fixture (A0) já fixou."""

_GENERIC_ERROR_MESSAGE = "Something went wrong. Please try again."

_MAX_TRACKED_SESSIONS = 10_000
"""Teto de sessões rastreadas em memória (revisão do #7, item não bloqueante 2): sem TTL
nem storage externo, uma sessão nova por `session_id` cresceria sem limite enquanto o
processo vive. Suficiente para a demo (um operador, poucas sessões por execução); ao
estourar, `_next_turn` descarta a sessão mais antiga (ordem de inserção) — na pior
hipótese ela reinicia do passo 1 na próxima mensagem, o que é aceitável aqui."""


class _NullEventPublisher:
    """`EventPublisher` (port, duck typing) que não faz nada — ver "Decisão de
    publicação" na docstring do módulo."""

    def publish(self, session_id: str, event: AgentEvent) -> None:
        return


@dataclass(frozen=True, slots=True)
class _OffsetClock:
    """`Clock` (port, duck typing) que soma um deslocamento fixo a outro `Clock` — só
    para o `created_at` do handoff bater com `_HANDOFF_CLOCK_OFFSET`."""

    base: Clock
    offset: timedelta

    def now(self) -> datetime:
        return self.base.now() + self.offset


def _sequential_id(prefix: str) -> Callable[[], str]:
    """`id_generator` determinístico (`apt_0001`, `apt_0002`, ...) — os casos de uso
    reais (B1/B2) usam UUID aleatório por padrão; o roteirizado precisa do mesmo id a
    cada execução para bater com os fixtures golden."""
    counter = itertools.count(1)
    lock = threading.Lock()

    def _next_id() -> str:
        with lock:
            n = next(counter)
        return f"{prefix}{n:04d}"

    return _next_id


class ScriptedAgent:
    """Agente roteirizado: nenhuma chamada de LLM, 5 passos fixos por sessão (depois
    disso, um retorno educado sem ferramenta). Todas as dependências são as MESMAS
    instâncias compartilhadas com o resto da API (`create_app`) — o agendamento/handoff
    que este agente cria aparece em `GET /appointments`/`GET /handoffs` e em
    `GET /events`, exatamente como o agente real (G4) faria.
    """

    def __init__(
        self,
        *,
        appointment_repo: AppointmentRepository,
        handoff_repo: HandoffRepository,
        service_catalog: ServiceCatalog,
        clock: Clock,
        calendar: BusinessCalendar,
    ) -> None:
        self._clock = clock
        self._service_catalog = service_catalog
        self._get_free_slots = GetFreeSlots(
            catalog=service_catalog,
            repository=appointment_repo,
            clock=clock,
            calendar=calendar,
        )
        self._book_appointment = BookAppointment(
            catalog=service_catalog,
            repository=appointment_repo,
            clock=clock,
            calendar=calendar,
            id_generator=_sequential_id("apt_"),
        )
        self._handoff_to_human = HandOffToHuman(
            repository=handoff_repo,
            publisher=_NullEventPublisher(),
            clock=_OffsetClock(base=clock, offset=_HANDOFF_CLOCK_OFFSET),
            id_generator=_sequential_id("ho_"),
        )
        self._state_lock = threading.Lock()
        self._turn_by_session: dict[str, int] = {}
        self._customer_name_by_session: dict[str, str] = {}

    def respond(self, session_id: str, message: str) -> Iterator[AgentEvent]:
        del message  # roteiro é posicional, não lê o conteúdo (ver docstring do módulo)
        yield TypingEvent()
        turn = self._next_turn(session_id)
        try:
            if turn == 1:
                yield from self._step_hours_and_price()
            elif turn == 2:
                yield from self._step_free_slots()
            elif turn == 3:
                yield from self._step_book(session_id)
            elif turn == 4:
                yield from self._step_handoff(session_id)
            elif turn == 5:
                yield from self._step_thanks()
            else:
                yield from self._step_fallback()
        except Exception:  # noqa: BLE001 - nunca derruba o stream SSE (mesma regra do G1)
            yield ErrorEvent(code="internal_error", message=_GENERIC_ERROR_MESSAGE)

    def _next_turn(self, session_id: str) -> int:
        with self._state_lock:
            is_new_session = session_id not in self._turn_by_session
            turn = self._turn_by_session.get(session_id, 0) + 1
            self._turn_by_session[session_id] = turn
            if is_new_session and len(self._turn_by_session) > _MAX_TRACKED_SESSIONS:
                oldest_session_id = next(iter(self._turn_by_session))
                del self._turn_by_session[oldest_session_id]
                self._customer_name_by_session.pop(oldest_session_id, None)
            return turn

    def _tomorrow(self) -> date:
        return self._clock.now().date() + timedelta(days=1)

    # Passo 1 — `contracts/fixtures/chat/01_hours_and_price` (sem ferramenta).
    def _step_hours_and_price(self) -> Iterator[AgentEvent]:
        yield from _tokens(
            "On Saturdays we're open ",
            "from 9 AM to 3 PM. ",
            "A haircut is $25 ",
            "(30 minutes). ",
            "Anything else I can help with?",
        )
        yield DoneEvent()

    # Passo 2 — `contracts/fixtures/chat/02_free_slots` (`get_free_slots` de verdade).
    def _step_free_slots(self) -> Iterator[AgentEvent]:
        yield ToolEvent(name="get_free_slots", status="running")
        result = self._get_free_slots.execute(self._tomorrow(), _SERVICE_ID)
        if not isinstance(result, FreeSlotsFound):
            yield ToolEvent(name="get_free_slots", status="error")
            yield ErrorEvent(code="internal_error", message=_GENERIC_ERROR_MESSAGE)
            return
        yield ToolEvent(name="get_free_slots", status="ok")
        yield from _tokens(
            "Sure! ",
            "Tomorrow afternoon I have ",
            "2:30 PM or 3:00 PM ",
            "open for a haircut. ",
            "Which one works for you?",
        )
        yield DoneEvent()

    # Passo 3 — `contracts/fixtures/chat/03_book` (`book_appointment` de verdade).
    def _step_book(self, session_id: str) -> Iterator[AgentEvent]:
        yield ToolEvent(name="book_appointment", status="running")
        now = self._clock.now()
        requested_at = datetime.combine(self._tomorrow(), time(15, 0), tzinfo=now.tzinfo)
        result = self._book_appointment.execute(_CUSTOMER_NAME, _SERVICE_ID, requested_at)
        if not isinstance(result, Booked):
            yield ToolEvent(name="book_appointment", status="error")
            yield ErrorEvent(code="internal_error", message=_GENERIC_ERROR_MESSAGE)
            return
        yield ToolEvent(name="book_appointment", status="ok")
        with self._state_lock:
            self._customer_name_by_session[session_id] = _CUSTOMER_NAME
        card = appointment_to_card(result.appointment, self._service_catalog).model_dump(
            mode="json"
        )
        yield AppointmentEvent(card=card)
        yield from _tokens(
            "You're booked, Alex! ",
            "Haircut tomorrow at 3:00 PM ",
            "for $25. ",
            "See you then!",
        )
        yield DoneEvent()

    # Passo 4 — `contracts/fixtures/chat/04_refund_handoff` (`handoff_to_human` de verdade).
    def _step_handoff(self, session_id: str) -> Iterator[AgentEvent]:
        yield ToolEvent(name="handoff_to_human", status="running")
        with self._state_lock:
            customer_name = self._customer_name_by_session.get(session_id, _CUSTOMER_NAME)
        result = self._handoff_to_human.execute(
            session_id=session_id,
            customer_name=customer_name,
            recent_context="Booked a haircut for tomorrow at 3:00 PM.",
            reason="refund",
            summary=(
                "Customer Alex Demo requests a refund, citing a bad previous visit. "
                "Has a haircut booked for Fri Jun 19, 3:00 PM. Needs a staff decision "
                "on the refund."
            ),
        )
        if not result.ok or result.handoff is None:
            yield ToolEvent(name="handoff_to_human", status="error")
            yield ErrorEvent(code="internal_error", message=_GENERIC_ERROR_MESSAGE)
            return
        yield ToolEvent(name="handoff_to_human", status="ok")
        card = handoff_to_card(result.handoff).model_dump(mode="json")
        yield HandoffEvent(card=card)
        yield from _tokens(
            "I'm sorry to hear that. ",
            "I can't process refunds myself, ",
            "but I've passed this to Sam ",
            "on our team, ",
            "who'll follow up with you shortly.",
        )
        yield DoneEvent()

    # Passo 5 — `contracts/fixtures/chat/06_thanks` (sem ferramenta).
    def _step_thanks(self) -> Iterator[AgentEvent]:
        yield from _tokens("You're welcome! ", "See you tomorrow.")
        yield DoneEvent()

    # Qualquer mensagem além do roteiro de 5 passos: resposta educada, sem ferramenta.
    def _step_fallback(self) -> Iterator[AgentEvent]:
        yield TokenEvent(text="Is there anything else I can help you with?")
        yield DoneEvent()


def _tokens(*chunks: str) -> Iterator[AgentEvent]:
    for chunk in chunks:
        yield TokenEvent(text=chunk)
