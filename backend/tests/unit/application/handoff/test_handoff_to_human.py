"""Testes do caso de uso `HandOffToHuman` (B2): grava o registro, publica o evento
`handoff`, nunca duplica um cartão para a mesma sessão e nunca deixa uma validação de
fronteira escapar como exceção.
"""

from __future__ import annotations

from datetime import UTC, datetime

from barber_demo.application.events import AgentEvent, HandoffEvent
from barber_demo.application.handoff import HandOffToHuman
from barber_demo.application.handoff.handoff_to_human import _CARD_REASON
from barber_demo.application.ports import Clock, HandoffRepository
from barber_demo.domain.handoff import HandoffReason, HandoffStatus
from barber_demo.infrastructure.handoff_repository import InMemoryHandoffRepository
from barber_demo.interfaces.http.dto import _REASON_TO_API

_NOW = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)


class _FixedClock:
    def now(self) -> datetime:
        return _NOW


class _RecordingPublisher:
    def __init__(self) -> None:
        self.published: list[tuple[str, AgentEvent]] = []

    def publish(self, session_id: str, event: AgentEvent) -> None:
        self.published.append((session_id, event))


def _build(
    repository: HandoffRepository | None = None,
) -> tuple[HandOffToHuman, HandoffRepository, _RecordingPublisher]:
    repo = repository if repository is not None else InMemoryHandoffRepository()
    publisher = _RecordingPublisher()
    clock: Clock = _FixedClock()
    use_case = HandOffToHuman(repository=repo, publisher=publisher, clock=clock)
    return use_case, repo, publisher


def test_valid_request_creates_handoff_with_system_injected_context() -> None:
    use_case, repo, publisher = _build()

    result = use_case.execute(
        session_id="session-1",
        customer_name="Alex Demo",
        recent_context="Cliente: o corte de ontem saiu torto, quero meu dinheiro de volta.",
        reason="refund",
        summary="Cliente pede reembolso, cita um corte mal feito na última visita.",
    )

    assert result.ok is True
    assert result.reused is False
    assert result.error is None
    handoff = result.handoff
    assert handoff is not None
    assert handoff.session_id == "session-1"
    assert handoff.customer_name == "Alex Demo"
    assert handoff.reason is HandoffReason.REFUND
    assert handoff.reason_raw == "refund"
    assert handoff.context == "Cliente: o corte de ontem saiu torto, quero meu dinheiro de volta."
    assert handoff.created_at == _NOW
    assert handoff.status is HandoffStatus.OPEN
    assert repo.find_open_for_session("session-1") is handoff


def test_unknown_reason_text_normalizes_to_other_but_keeps_raw_text() -> None:
    use_case, _repo, _publisher = _build()

    result = use_case.execute(
        session_id="session-1",
        customer_name="Alex Demo",
        recent_context="",
        reason="não sei explicar o motivo",
        summary="Cliente insatisfeito, motivo pouco claro na conversa.",
    )

    assert result.ok is True
    assert result.handoff is not None
    assert result.handoff.reason is HandoffReason.OTHER
    assert result.handoff.reason_raw == "não sei explicar o motivo"


def test_publishes_handoff_event_with_the_frozen_card_fields() -> None:
    use_case, _repo, publisher = _build()

    result = use_case.execute(
        session_id="session-1",
        customer_name="Alex Demo",
        recent_context="algum contexto interno",
        reason="complaint",
        summary="Cliente reclama do atendimento recebido na última visita.",
    )

    assert result.handoff is not None
    assert len(publisher.published) == 1
    session_id, event = publisher.published[0]
    assert session_id == "session-1"
    assert isinstance(event, HandoffEvent)
    assert event.card["handoff_id"] == result.handoff.id
    assert event.card["customer_name"] == "Alex Demo"
    assert event.card["reason"] == "complaint"
    assert event.card["status"] == "queued"
    # context/reason_raw não vazam para o card: é detalhe interno do registro.
    assert "context" not in event.card
    assert "reason_raw" not in event.card


def test_blank_summary_is_rejected_as_a_typed_result_not_an_exception() -> None:
    use_case, _repo, publisher = _build()

    result = use_case.execute(
        session_id="session-1",
        customer_name="Alex Demo",
        recent_context="",
        reason="refund",
        summary="   ",
    )

    assert result.ok is False
    assert result.handoff is None
    assert result.error is not None and "vazio" in result.error
    assert publisher.published == []


def test_summary_too_short_is_rejected_as_a_typed_result() -> None:
    use_case, _repo, publisher = _build()

    result = use_case.execute(
        session_id="session-1",
        customer_name="Alex Demo",
        recent_context="",
        reason="refund",
        summary="curto",
    )

    assert result.ok is False
    assert result.error is not None
    assert publisher.published == []


def test_blank_session_id_is_rejected_as_a_typed_result() -> None:
    use_case, _repo, publisher = _build()

    result = use_case.execute(
        session_id="   ",
        customer_name="Alex Demo",
        recent_context="",
        reason="refund",
        summary="Resumo válido e com tamanho suficiente para a equipe decidir.",
    )

    assert result.ok is False
    assert result.handoff is None
    assert publisher.published == []


def test_blank_customer_name_is_rejected_as_a_typed_result() -> None:
    use_case, _repo, publisher = _build()

    result = use_case.execute(
        session_id="session-1",
        customer_name="   ",
        recent_context="",
        reason="refund",
        summary="Resumo válido e com tamanho suficiente para a equipe decidir.",
    )

    assert result.ok is False
    assert result.handoff is None
    assert publisher.published == []


def test_repeated_call_for_the_same_session_reuses_the_existing_handoff() -> None:
    use_case, repo, publisher = _build()

    first = use_case.execute(
        session_id="session-1",
        customer_name="Alex Demo",
        recent_context="contexto inicial",
        reason="refund",
        summary="Cliente pede reembolso do último corte, recebido pela segunda vez.",
    )
    second = use_case.execute(
        session_id="session-1",
        customer_name="Alex Demo",
        recent_context="contexto inicial",
        reason="refund",
        summary="Cliente pede reembolso do último corte, recebido pela segunda vez.",
    )

    assert first.reused is False
    assert second.ok is True
    assert second.reused is True
    assert second.handoff is not None and first.handoff is not None
    assert second.handoff.id == first.handoff.id
    assert len(repo.list_open()) == 1
    # só um evento foi publicado: a segunda chamada não cria um novo cartão.
    assert len(publisher.published) == 1


def test_two_sessions_with_the_same_customer_name_do_not_share_a_handoff() -> None:
    """Teste obrigatório da revisão: nome de cliente é texto livre, não identidade —
    duas sessões diferentes com o mesmo `customer_name` não podem reaproveitar o
    handoff uma da outra."""
    use_case, _repo, publisher = _build()

    first = use_case.execute(
        session_id="session-1",
        customer_name="Alex Demo",
        recent_context="Alex, sessão 1: pede reembolso de um corte malfeito.",
        reason="refund",
        summary="Alex (sessão 1) pede reembolso de um corte malfeito na última visita.",
    )
    second = use_case.execute(
        session_id="session-2",
        customer_name="Alex Demo",
        recent_context="Alex, sessão 2: reclama de atraso no atendimento.",
        reason="complaint",
        summary="Alex (sessão 2) reclama de atraso no atendimento, sem relação com a sessão 1.",
    )

    assert first.ok is True and second.ok is True
    assert first.handoff is not None and second.handoff is not None
    assert first.handoff.id != second.handoff.id
    assert second.reused is False
    assert second.handoff.context != first.handoff.context
    assert len(publisher.published) == 2


def test_new_request_after_resolution_creates_a_fresh_handoff() -> None:
    use_case, repo, _publisher = _build()

    first = use_case.execute(
        session_id="session-1",
        customer_name="Alex Demo",
        recent_context="",
        reason="refund",
        summary="Primeiro pedido de reembolso do cliente nesta sessão.",
    )
    assert first.handoff is not None
    repo.add(first.handoff.resolve())

    second = use_case.execute(
        session_id="session-1",
        customer_name="Alex Demo",
        recent_context="",
        reason="complaint",
        summary="Segundo pedido, agora uma reclamação, após o primeiro ser resolvido.",
    )

    assert second.ok is True
    assert second.reused is False
    assert second.handoff is not None
    assert second.handoff.id != first.handoff.id


def test_card_reason_translation_matches_the_rest_handoffs_endpoint() -> None:
    """Nit da revisão do H4 (#37, Revisor Python): `handoff_card` (usado pelo
    `/events` ao vivo e, desde o H4, pelo card de `/chat` no modo real) e
    `interfaces.http.dto.handoff_to_card` (usado por `GET /handoffs`) traduzem
    `HandoffReason` para o mesmo vocabulário do contrato A0 (`docs/api-contract.md`
    §3.2) a partir de tabelas DUPLICADAS (não importadas uma da outra: `application`
    não pode depender de `interfaces`). Este teste existe só para as duas nunca
    derivarem sem que um teste quebre — compara as duas tabelas membro a membro,
    para todos os 4 valores de `HandoffReason`, não só os que a demo exercita."""
    assert set(_CARD_REASON) == set(HandoffReason) == set(_REASON_TO_API)
    for reason in HandoffReason:
        assert _CARD_REASON[reason] == _REASON_TO_API[reason], (
            f"_CARD_REASON e _REASON_TO_API divergem para {reason!r}: "
            f"{_CARD_REASON[reason]!r} != {_REASON_TO_API[reason]!r}"
        )
