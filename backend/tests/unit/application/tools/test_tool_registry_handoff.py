"""Testes de `ToolRegistry.call("handoff_to_human", ...)` (ticket G3): `session_id`,
`customer_name` e `recent_context` vêm sempre de `ToolContext` (injetado fora do
controle do modelo), nunca de `arguments` — nota da implementação de B2 registrada no
ticket.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from barber_demo.application.events import HandoffEvent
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

    def record(self, appointment_id: str, session_id: str) -> None:
        self.owners.setdefault(appointment_id, session_id)

    def session_id_for(self, appointment_id: str) -> str | None:
        return self.owners.get(appointment_id)


_TZ = UTC
_NOW = datetime(2026, 6, 18, 13, 0, tzinfo=_TZ)
_VALID_SUMMARY = "Customer asks for a refund over a bad haircut from last week."


class _FixedClock:
    def now(self) -> datetime:
        return _NOW


class _RecordingPublisher:
    def __init__(self) -> None:
        self.published: list[tuple[str, object]] = []

    def publish(self, session_id: str, event: object) -> None:
        self.published.append((session_id, event))


def _registry(
    publisher: _RecordingPublisher, repository: InMemoryHandoffRepository
) -> ToolRegistry:
    catalog = InMemoryServiceCatalog()
    appointment_repository = InMemoryAppointmentRepository()
    clock = _FixedClock()
    calendar = BusinessCalendar(tz=ZoneInfo("America/Phoenix"))
    return ToolRegistry(
        get_free_slots=GetFreeSlots(
            catalog=catalog, repository=appointment_repository, clock=clock, calendar=calendar
        ),
        book_appointment=BookAppointment(
            catalog=catalog, repository=appointment_repository, clock=clock, calendar=calendar
        ),
        cancel_appointment=CancelAppointment(repository=appointment_repository, clock=clock),
        handoff_to_human=HandOffToHuman(repository=repository, publisher=publisher, clock=clock),
        appointment_ownership=_InMemoryAppointmentOwnership(),
    )


def test_handoff_uses_the_injected_session_identity_not_model_arguments() -> None:
    publisher = _RecordingPublisher()
    registry = _registry(publisher, InMemoryHandoffRepository())

    result = registry.call(
        "handoff_to_human",
        {
            "reason": "refund",
            "summary": _VALID_SUMMARY,
            # Um provider poderia enviar campos extras; o schema não os oferece, e o
            # registro nunca os usa para decidir identidade.
            "session_id": "attacker-session",
            "customer_name": "Someone Else",
        },
        context=ToolContext(
            session_id="session-1",
            customer_name="Alex Demo",
            recent_context="Customer: my last haircut was bad, I want my money back.",
        ),
    )

    assert result.ok is True
    assert result.data["status"] == "queued"
    assert "handoff_id" in result.data

    # Cartão completo do contrato (`docs/api-contract.md` §3.2), aninhado sob "handoff"
    # (mesmo padrão de "confirmation" em `_call_book_appointment`) — bug do H4 (#37):
    # antes desta correção só "handoff_id"/"status" apareciam aqui, e o `/chat` no modo
    # real devolvia um `HandoffEvent` incompleto, que o Flutter recusava.
    card = result.data["handoff"]
    assert isinstance(card, dict)
    assert card.keys() == {
        "handoff_id",
        "customer_name",
        "reason",
        "summary",
        "created_at",
        "status",
    }
    assert card["customer_name"] == "Alex Demo"
    assert card["reason"] == "refund"
    assert card["handoff_id"] == result.data["handoff_id"]

    assert len(publisher.published) == 1
    session_id, event = publisher.published[0]
    assert session_id == "session-1"
    assert isinstance(event, HandoffEvent)
    assert event.card["customer_name"] == "Alex Demo"


def test_handoff_card_translates_reason_to_the_contract_vocabulary() -> None:
    """`reason` no card é o vocabulário do contrato (`late_cancellation`, `out_of_scope`),
    não o enum interno de domínio (`cancellation_out_of_policy`, `other`) — os dois só
    coincidem por acaso para refund/complaint, o que escondeu este bug até o H4 (#37)."""
    registry = _registry(_RecordingPublisher(), InMemoryHandoffRepository())

    result = registry.call(
        "handoff_to_human",
        {"reason": "late_cancellation", "summary": _VALID_SUMMARY},
        context=ToolContext(session_id="session-1", customer_name="Alex Demo"),
    )

    assert result.ok is True
    card = result.data["handoff"]
    assert isinstance(card, dict)
    assert card["reason"] == "late_cancellation"


def test_repeated_call_in_the_same_session_is_reused_not_duplicated() -> None:
    publisher = _RecordingPublisher()
    repository = InMemoryHandoffRepository()
    registry = _registry(publisher, repository)
    context = ToolContext(session_id="session-1", customer_name="Alex Demo")

    first = registry.call(
        "handoff_to_human", {"reason": "refund", "summary": _VALID_SUMMARY}, context=context
    )
    second = registry.call(
        "handoff_to_human", {"reason": "refund", "summary": _VALID_SUMMARY}, context=context
    )

    assert first.ok is True and second.ok is True
    assert first.data["handoff_id"] == second.data["handoff_id"]
    assert second.data.get("reused") is True
    assert len(publisher.published) == 1


def test_unknown_reason_text_still_queues_without_raising() -> None:
    registry = _registry(_RecordingPublisher(), InMemoryHandoffRepository())

    result = registry.call(
        "handoff_to_human",
        {"reason": "not a known category", "summary": _VALID_SUMMARY},
        context=ToolContext(session_id="session-1", customer_name="Alex Demo"),
    )

    assert result.ok is True


def test_empty_summary_is_rejected_with_the_contract_error_code() -> None:
    registry = _registry(_RecordingPublisher(), InMemoryHandoffRepository())

    result = registry.call(
        "handoff_to_human",
        {"reason": "refund", "summary": "  "},
        context=ToolContext(session_id="session-1", customer_name="Alex Demo"),
    )

    assert result.ok is False
    assert result.error == "empty_summary"


def test_too_short_summary_is_rejected_with_the_contract_error_code() -> None:
    registry = _registry(_RecordingPublisher(), InMemoryHandoffRepository())

    result = registry.call(
        "handoff_to_human",
        {"reason": "refund", "summary": "too short"},
        context=ToolContext(session_id="session-1", customer_name="Alex Demo"),
    )

    assert result.ok is False
    assert result.error == "empty_summary"


def test_missing_session_identity_never_raises_and_never_calls_the_use_case() -> None:
    publisher = _RecordingPublisher()
    registry = _registry(publisher, InMemoryHandoffRepository())

    result = registry.call(
        "handoff_to_human",
        {"reason": "refund", "summary": _VALID_SUMMARY},
        context=ToolContext(session_id="session-1"),  # sem customer_name
    )

    assert result.ok is False
    assert result.error == "missing_execution_context"
    assert publisher.published == []


def test_refund_wording_from_the_customer_forces_reason_refund_even_if_model_said_complaint() -> (
    None
):
    """Achado do #39: o modelo variava entre `refund` e `complaint` para a mesma
    mensagem do cliente ("Last time was bad. I want a refund."). `recent_context` é
    mecânico (nunca escrito pelo modelo), então a correção não depende do LLM
    acertar — testável sem LLM, como o ticket pediu."""
    registry = _registry(_RecordingPublisher(), InMemoryHandoffRepository())

    result = registry.call(
        "handoff_to_human",
        {"reason": "complaint", "summary": _VALID_SUMMARY},
        context=ToolContext(
            session_id="session-1",
            customer_name="Alex Demo",
            recent_context="user: Last time was bad. I want a refund.",
        ),
    )

    assert result.ok is True
    card = result.data["handoff"]
    assert isinstance(card, dict)
    assert card["reason"] == "refund"


def test_refund_wording_match_is_case_insensitive_and_also_matches_money_back() -> None:
    registry = _registry(_RecordingPublisher(), InMemoryHandoffRepository())

    result = registry.call(
        "handoff_to_human",
        {"reason": "other", "summary": _VALID_SUMMARY},
        context=ToolContext(
            session_id="session-1",
            customer_name="Alex Demo",
            recent_context="user: I WANT MY MONEY BACK for that haircut.",
        ),
    )

    assert result.ok is True
    card = result.data["handoff"]
    assert isinstance(card, dict)
    assert card["reason"] == "refund"


def test_older_refund_request_does_not_color_a_later_unrelated_handoff() -> None:
    """Revisão do Revisor Python (#39, 1ª rodada): olhar todas as linhas `user:` do
    histórico fazia um pedido de reembolso MAIS ANTIGO nesta mesma conversa colorir
    como "refund" um handoff posterior por outro motivo. Só a mensagem do turno
    atual (a última linha `user:`) conta."""
    registry = _registry(_RecordingPublisher(), InMemoryHandoffRepository())

    result = registry.call(
        "handoff_to_human",
        {"reason": "complaint", "summary": _VALID_SUMMARY},
        context=ToolContext(
            session_id="session-1",
            customer_name="Alex Demo",
            recent_context=(
                "user: I want a refund for my last haircut.\n"
                "assistant: I'm sorry to hear that. A team member will follow up.\n"
                "user: Also, the staff member was rude to me."
            ),
        ),
    )

    assert result.ok is True
    card = result.data["handoff"]
    assert isinstance(card, dict)
    assert card["reason"] == "complaint"


def test_the_agents_own_reply_mentioning_refund_does_not_force_the_reason() -> None:
    """Só linhas `user:` contam: o agente pode escrever "no refunds are promised"
    numa resposta anterior (política de nunca prometer reembolso) sem que isso vire
    um reembolso de verdade na próxima chamada desta sessão."""
    registry = _registry(_RecordingPublisher(), InMemoryHandoffRepository())

    result = registry.call(
        "handoff_to_human",
        {"reason": "complaint", "summary": _VALID_SUMMARY},
        context=ToolContext(
            session_id="session-1",
            customer_name="Alex Demo",
            recent_context=(
                "user: My haircut was bad.\n"
                "assistant: I can't promise a refund myself, but a team member will."
            ),
        ),
    )

    assert result.ok is True
    card = result.data["handoff"]
    assert isinstance(card, dict)
    assert card["reason"] == "complaint"


def test_rejects_malformed_summary_argument_without_raising() -> None:
    registry = _registry(_RecordingPublisher(), InMemoryHandoffRepository())

    result = registry.call(
        "handoff_to_human",
        {"reason": "refund", "summary": 12345},
        context=ToolContext(session_id="session-1", customer_name="Alex Demo"),
    )

    assert result.ok is False
    assert result.error == "invalid_arguments"
