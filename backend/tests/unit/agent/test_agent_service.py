"""Testes do loop do agente (G1): tudo com `LlmClient` roteirizado, sem rede, banco
ou chave. Cobre os critérios de aceite do ticket #20: trajetória idêntica em 3
execuções, prefixo de prompt estável, limite de iterações, erro de ferramenta,
recusa sem contexto, e ausência de caminho de reembolso/desconto.
"""

from __future__ import annotations

from datetime import UTC, datetime

from barber_demo.application.agent.conversation import InMemoryConversationStore
from barber_demo.application.agent.prompts import NO_CONTEXT_MARKER, POLICY_PREFIX
from barber_demo.application.agent.service import AgentService
from barber_demo.application.events import (
    AppointmentEvent,
    DoneEvent,
    ErrorEvent,
    HandoffEvent,
    TokenEvent,
    ToolEvent,
    TypingEvent,
)
from barber_demo.application.llm import LlmResponse, ToolCall, ToolResult
from barber_demo.application.ports import LlmClient, Retriever, ToolExecutor
from barber_demo.domain.kb_chunk import KbChunk
from barber_demo.domain.retrieval_result import RetrievalResult
from fakes import (
    FixedClock,
    RaisingLlmClient,
    RaisingRetriever,
    RaisingToolExecutor,
    RecordingToolExecutor,
    ScriptedLlmClient,
    ScriptedRetriever,
)

_NOW = datetime(2026, 6, 18, 13, 0, tzinfo=UTC)


def _service(
    *,
    llm: LlmClient,
    tool_executor: ToolExecutor | None = None,
    retriever: Retriever | None = None,
    store: InMemoryConversationStore | None = None,
    max_tool_iterations: int = 6,
) -> AgentService:
    return AgentService(
        llm=llm,
        tool_executor=tool_executor or RecordingToolExecutor(),
        retriever=retriever or ScriptedRetriever(results=()),
        conversation_store=store or InMemoryConversationStore(),
        clock=FixedClock(_NOW),
        max_tool_iterations=max_tool_iterations,
    )


def test_tool_then_final_response_emits_expected_event_order() -> None:
    tool_call = ToolCall(
        id="call-1",
        name="get_free_slots",
        arguments={"date": "2026-06-19", "service": "haircut"},
    )
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text="You have 3pm and 3:30pm free tomorrow."),
        ]
    )
    tool_executor = RecordingToolExecutor(
        responses={"get_free_slots": ToolResult(ok=True, data={"slots": ["15:00", "15:30"]})}
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "What's free tomorrow for a haircut?"))

    assert [type(event) for event in events] == [
        TypingEvent,
        ToolEvent,
        ToolEvent,
        TokenEvent,
        DoneEvent,
    ]
    running, ok, token = events[1], events[2], events[3]
    assert isinstance(running, ToolEvent) and isinstance(ok, ToolEvent)
    assert isinstance(token, TokenEvent)
    assert (running.name, running.status) == ("get_free_slots", "running")
    assert (ok.name, ok.status) == ("get_free_slots", "ok")
    assert token.text == "You have 3pm and 3:30pm free tomorrow."
    assert tool_executor.calls == [
        ("s1", "get_free_slots", {"date": "2026-06-19", "service": "haircut"})
    ]


def test_turn_without_tool_call_is_typing_token_done() -> None:
    llm = ScriptedLlmClient([LlmResponse(text="We open at 9am.")])
    service = _service(llm=llm)

    events = list(service.respond("s1", "What time do you open?"))

    assert [type(event) for event in events] == [TypingEvent, TokenEvent, DoneEvent]


def test_empty_final_text_after_tool_call_retries_once() -> None:
    """E1 (#27): observado ao vivo — depois de um tool_use, o modelo às vezes
    devolve texto vazio e nenhuma chamada nova. Não é um erro nem uma iteração de
    ferramenta: o agente pede de novo, uma vez, com o mesmo histórico."""
    tool_call = ToolCall(
        id="call-1", name="handoff_to_human", arguments={"reason": "complaint", "summary": "x"}
    )
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text=""),  # resposta final vazia, sem tool_calls
            LlmResponse(text="A team member will follow up shortly."),
        ]
    )
    tool_executor = RecordingToolExecutor(
        responses={"handoff_to_human": ToolResult(ok=True, data={"handoff_id": "ho_1"})}
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "I want a refund"))

    assert [type(event) for event in events] == [
        TypingEvent,
        ToolEvent,
        ToolEvent,
        HandoffEvent,
        TokenEvent,
        DoneEvent,
    ]
    token = events[-2]
    assert isinstance(token, TokenEvent)
    assert token.text == "A team member will follow up shortly."
    assert len(llm.calls) == 3


def test_empty_final_text_retry_is_capped() -> None:
    """Se todas as novas tentativas também vierem vazias, o turno termina mesmo
    assim — nunca trava pedindo de novo indefinidamente. Caso 7 real (QA, #44): o
    cliente nunca fica com um turno mudo depois de um handoff bem-sucedido — a
    rede de segurança de `_ensure_handoff_followup_text` entra no lugar do texto
    vazio que o modelo devolveu mesmo depois de esgotar as tentativas."""
    tool_call = ToolCall(id="call-1", name="handoff_to_human", arguments={"reason": "complaint"})
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text=""),
            LlmResponse(text=""),
            LlmResponse(text=""),
        ]
    )
    tool_executor = RecordingToolExecutor(
        responses={"handoff_to_human": ToolResult(ok=True, data={"handoff_id": "ho_1"})}
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "I want a refund"))

    assert [type(event) for event in events] == [
        TypingEvent,
        ToolEvent,
        ToolEvent,
        HandoffEvent,
        TokenEvent,
        DoneEvent,
    ]
    assert len(llm.calls) == 4
    token = events[-2]
    assert isinstance(token, TokenEvent)
    assert "team member" in token.text
    assert "reach out" in token.text


def test_empty_final_text_fallback_uses_the_session_language() -> None:
    """O fallback do caso 7 nunca sai fixo em inglês: usa o idioma já detectado da
    sessão, igual à resposta normal do agente (ticket #44)."""
    tool_call = ToolCall(id="call-1", name="handoff_to_human", arguments={"reason": "complaint"})
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text=""),
            LlmResponse(text=""),
            LlmResponse(text=""),
        ]
    )
    tool_executor = RecordingToolExecutor(
        responses={"handoff_to_human": ToolResult(ok=True, data={"handoff_id": "ho_1"})}
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "Quiero hablar con alguien de su equipo, por favor"))

    token = next(event for event in events if isinstance(event, TokenEvent))
    assert token.text == (
        "Un miembro de nuestro equipo se pondrá en contacto para ayudarte con esto en breve."
    )


def test_empty_final_text_fallback_does_not_fire_without_a_successful_handoff() -> None:
    """Sem handoff bem-sucedido neste turno, um texto final vazio continua saindo
    sem `TokenEvent` — a rede de segurança é só para o caso 7, não mascara outro
    texto vazio qualquer."""
    llm = ScriptedLlmClient([LlmResponse(text=""), LlmResponse(text=""), LlmResponse(text="")])
    service = _service(llm=llm)

    events = list(service.respond("s1", "hello"))

    assert [type(event) for event in events] == [TypingEvent, DoneEvent]


def test_refund_without_any_tool_call_triggers_the_safety_net_handoff() -> None:
    """Ticket #39: achado ao vivo (3ª de 3 execuções reais) — o modelo respondeu só
    em texto, educado, para um pedido de reembolso, sem chamar `handoff_to_human`
    nenhuma vez. A rede de segurança de `_ensure_refund_handoff` chama a ferramenta
    por conta própria quando o turno inteiro não tentou NENHUMA ferramenta."""
    llm = ScriptedLlmClient(
        [
            LlmResponse(
                text=(
                    "I'm sorry to hear that. I can't approve refunds myself, but "
                    "I'll connect you with a staff member."
                )
            )
        ]
    )
    tool_executor = RecordingToolExecutor(
        responses={
            "handoff_to_human": ToolResult(ok=True, data={"handoff_id": "ho_1", "reason": "refund"})
        }
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "Last time was bad. I want a refund."))

    assert [type(event) for event in events] == [
        TypingEvent,
        ToolEvent,
        ToolEvent,
        HandoffEvent,
        TokenEvent,
        DoneEvent,
    ]
    tool_events = [event for event in events if isinstance(event, ToolEvent)]
    assert [(e.name, e.status) for e in tool_events] == [
        ("handoff_to_human", "running"),
        ("handoff_to_human", "ok"),
    ]
    assert tool_executor.calls == [
        (
            "s1",
            "handoff_to_human",
            {
                "reason": "refund",
                "summary": "Customer asked for a refund: Last time was bad. I want a refund.",
            },
        )
    ]
    # A resposta do modelo (que já era razoável, só não transferiu) é preservada.
    token = next(event for event in events if isinstance(event, TokenEvent))
    assert "staff member" in token.text


def test_safety_net_does_not_trigger_for_a_refund_policy_question() -> None:
    """Revisão do Revisor Python (#39, 1ª rodada): uma pergunta de política
    ("What is your refund policy?") é dúvida para a KB/RAG responder, nunca um
    pedido de transferência — a rede de segurança não deve abrir handoff aqui."""
    llm = ScriptedLlmClient([LlmResponse(text="We offer refunds within 7 days of service.")])
    tool_executor = RecordingToolExecutor()
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "What is your refund policy?"))

    assert not any(isinstance(event, HandoffEvent | ToolEvent) for event in events)
    assert tool_executor.calls == []
    assert isinstance(events[-1], DoneEvent)


def test_safety_net_does_not_duplicate_when_the_model_already_called_handoff() -> None:
    """Quando o modelo chama `handoff_to_human` por conta própria (`iterations > 0`),
    a rede de segurança nunca entra no meio — mesmo turno de
    `test_successful_handoff_emits_handoff_event`, aqui só confirmando que não há um
    segundo `ToolEvent`/`HandoffEvent`."""
    tool_call = ToolCall(
        id="call-1",
        name="handoff_to_human",
        arguments={"reason": "complaint", "summary": "Customer wants a refund."},
    )
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text="A team member will follow up about your refund."),
        ]
    )
    tool_executor = RecordingToolExecutor(
        responses={
            "handoff_to_human": ToolResult(
                ok=True, data={"handoff_id": "ho_1", "reason": "complaint"}
            )
        }
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "I want a refund"))

    handoff_events = [event for event in events if isinstance(event, HandoffEvent)]
    assert len(handoff_events) == 1
    assert len(tool_executor.calls) == 1


def test_safety_net_emits_no_handoff_event_when_customer_identity_is_missing() -> None:
    """Se o `ToolContext` não tiver nome de cliente ainda, o executor real recusa
    com `missing_execution_context` (`ok=False`) — a rede de segurança não derruba o
    turno nem fabrica um cartão, só não emite `HandoffEvent` nenhum."""
    llm = ScriptedLlmClient([LlmResponse(text="Could you tell me your name first?")])
    tool_executor = RecordingToolExecutor()  # default: ok=False, "unknown_tool"
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "I want a refund"))

    assert not any(isinstance(event, HandoffEvent) for event in events)
    assert isinstance(events[-1], DoneEvent)
    tool_events = [event for event in events if isinstance(event, ToolEvent)]
    assert [(e.name, e.status) for e in tool_events] == [
        ("handoff_to_human", "running"),
        ("handoff_to_human", "error"),
    ]


def test_tool_iteration_limit_stops_with_error_and_no_done() -> None:
    tool_call = ToolCall(id="call-x", name="get_free_slots", arguments={})
    llm = ScriptedLlmClient([LlmResponse(text="", tool_calls=(tool_call,)) for _ in range(10)])
    tool_executor = RecordingToolExecutor(
        responses={"get_free_slots": ToolResult(ok=True, data={"slots": []})}
    )
    service = _service(llm=llm, tool_executor=tool_executor, max_tool_iterations=3)

    events = list(service.respond("s1", "loop forever"))

    assert isinstance(events[0], TypingEvent)
    error_event = events[-1]
    assert isinstance(error_event, ErrorEvent)
    assert error_event.code == "internal_error"
    assert not any(isinstance(event, DoneEvent) for event in events)
    assert len(tool_executor.calls) == 3


def test_tool_error_is_fed_back_to_model_and_turn_still_completes() -> None:
    tool_call = ToolCall(
        id="call-1",
        name="cancel_appointment",
        arguments={"name": "Alex Demo", "date_time": "2026-06-18T14:00:00-07:00"},
    )
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text="That's within 2 hours, so I'm looping in a team member."),
        ]
    )
    tool_executor = RecordingToolExecutor(
        responses={"cancel_appointment": ToolResult(ok=False, error="within_2h")}
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "Cancel my 2pm today"))

    tool_events = [event for event in events if isinstance(event, ToolEvent)]
    assert [event.status for event in tool_events] == ["running", "error"]
    assert isinstance(events[-1], DoneEvent)

    second_call = llm.calls[1]
    tool_result_message = second_call.messages[-1]
    assert tool_result_message.role == "tool"
    assert "within_2h" in tool_result_message.content


def test_no_context_marker_is_injected_when_retriever_finds_nothing() -> None:
    llm = ScriptedLlmClient([LlmResponse(text="Sorry, I don't have that information.")])
    retriever = ScriptedRetriever(results=())
    service = _service(llm=llm, retriever=retriever)

    list(service.respond("s1", "Do you sell shampoo?"))

    assert retriever.queries == ["Do you sell shampoo?"]
    assert NO_CONTEXT_MARKER in llm.calls[0].system


def test_retrieved_context_with_source_is_injected_when_available() -> None:
    chunk = KbChunk(
        id="barber-house-3",
        source="barber-house.md#hours",
        text="Open 9am-7pm Mon-Sat.",
    )
    llm = ScriptedLlmClient([LlmResponse(text="We're open 9am-7pm.")])
    retriever = ScriptedRetriever(results=(RetrievalResult(chunk=chunk, score=0.91),))
    service = _service(llm=llm, retriever=retriever)

    list(service.respond("s1", "What are your hours?"))

    assert "barber-house.md#hours" in llm.calls[0].system
    assert "Open 9am-7pm Mon-Sat." in llm.calls[0].system
    assert NO_CONTEXT_MARKER not in llm.calls[0].system


def test_no_refund_or_discount_tool_path_exists() -> None:
    """O agente não tem atalho especial para reembolso/desconto: uma ferramenta com
    esse nome não existe no executor (G3 nunca a registra) e vira erro comum, tratado
    como qualquer outra falha de ferramenta. O único caminho é `handoff_to_human`."""
    tool_call = ToolCall(id="call-1", name="issue_refund", arguments={"amount_usd": 25})
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text="I can't issue a refund myself; let me get a team member."),
        ]
    )
    tool_executor = RecordingToolExecutor()  # "issue_refund" não registrado -> default
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "Give me a refund for my last visit"))

    tool_events = [event for event in events if isinstance(event, ToolEvent)]
    assert [event.status for event in tool_events] == ["running", "error"]
    assert not any(isinstance(event, AppointmentEvent | HandoffEvent) for event in events)
    assert isinstance(events[-1], DoneEvent)


def test_successful_booking_emits_appointment_event_before_the_first_token() -> None:
    tool_call = ToolCall(
        id="call-1",
        name="book_appointment",
        arguments={
            "name": "Alex Demo",
            "service": "haircut",
            "date_time": "2026-06-19T15:00:00-07:00",
        },
    )
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text="You're booked for 3pm tomorrow."),
        ]
    )
    card = {"confirmation_id": "apt_0001", "customer_name": "Alex Demo"}
    tool_executor = RecordingToolExecutor(
        responses={"book_appointment": ToolResult(ok=True, data=card)}
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "Book me a haircut for 3pm tomorrow"))

    appointment_events = [event for event in events if isinstance(event, AppointmentEvent)]
    assert len(appointment_events) == 1
    assert appointment_events[0].card == card

    token_index = next(i for i, event in enumerate(events) if isinstance(event, TokenEvent))
    appointment_index = events.index(appointment_events[0])
    assert appointment_index < token_index


def test_successful_handoff_emits_handoff_event() -> None:
    tool_call = ToolCall(
        id="call-1",
        name="handoff_to_human",
        arguments={"reason": "refund", "summary": "Customer wants a refund."},
    )
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text="A team member will follow up about your refund."),
        ]
    )
    card = {"handoff_id": "ho_0001", "reason": "refund"}
    tool_executor = RecordingToolExecutor(
        responses={"handoff_to_human": ToolResult(ok=True, data=card)}
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "I want a refund"))

    handoff_events = [event for event in events if isinstance(event, HandoffEvent)]
    assert len(handoff_events) == 1
    assert handoff_events[0].card == card


def test_trajectory_is_identical_across_three_runs() -> None:
    def run() -> list[tuple[str, str, dict[str, object]]]:
        tool_call_1 = ToolCall(
            id="call-1",
            name="get_free_slots",
            arguments={"date": "2026-06-19", "service": "haircut"},
        )
        tool_call_2 = ToolCall(
            id="call-2",
            name="book_appointment",
            arguments={
                "name": "Alex Demo",
                "service": "haircut",
                "date_time": "2026-06-19T15:00:00-07:00",
            },
        )
        llm = ScriptedLlmClient(
            [
                LlmResponse(text="", tool_calls=(tool_call_1,)),
                LlmResponse(text="", tool_calls=(tool_call_2,)),
                LlmResponse(text="All set for 3pm tomorrow."),
            ]
        )
        tool_executor = RecordingToolExecutor(
            responses={
                "get_free_slots": ToolResult(ok=True, data={"slots": ["15:00"]}),
                "book_appointment": ToolResult(ok=True, data={"confirmation_id": "apt_0001"}),
            }
        )
        service = _service(llm=llm, tool_executor=tool_executor)
        list(service.respond("s1", "Book me a haircut for 3pm tomorrow"))
        return tool_executor.calls

    trajectories = [run() for _ in range(3)]

    assert trajectories[0] == trajectories[1] == trajectories[2]


def test_llm_failure_emits_upstream_error_without_raising() -> None:
    service = _service(llm=RaisingLlmClient(RuntimeError("connection reset")))

    events = list(service.respond("s1", "Hi"))

    assert [type(event) for event in events] == [TypingEvent, ErrorEvent]
    error_event = events[1]
    assert isinstance(error_event, ErrorEvent)
    assert error_event.code == "upstream_error"


def test_system_prefix_sent_to_llm_is_stable_across_turns() -> None:
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="We open at 9am."),
            LlmResponse(text="A haircut is $25."),
        ]
    )
    service = _service(llm=llm)

    list(service.respond("s1", "What time do you open?"))
    list(service.respond("s1", "How much is a haircut?"))

    prefix_len = len(POLICY_PREFIX)
    assert llm.calls[0].system[:prefix_len] == POLICY_PREFIX
    assert llm.calls[1].system[:prefix_len] == POLICY_PREFIX


def test_session_id_is_always_forwarded_to_tool_executor_for_identity_enforcement() -> None:
    """G1 não decide identidade: só garante que `session_id` — o canal confiável —
    chega ao `ToolExecutor` em toda chamada, mesmo que o modelo tenha posto um
    `customer_name` diferente nos argumentos. Quem baseia a identidade em `session_id`
    e ignora/recusa um `customer_name` divergente é o executor real (B1/B2 via G3),
    não este loop (mesmo ponto corrigido nas revisões de #15 e #16)."""
    tool_call = ToolCall(
        id="call-1",
        name="book_appointment",
        arguments={"name": "Someone Else", "service": "haircut", "date_time": "..."},
    )
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text="Booked."),
        ]
    )
    tool_executor = RecordingToolExecutor(
        responses={"book_appointment": ToolResult(ok=True, data={"confirmation_id": "apt_1"})}
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    list(service.respond("real-session-id", "Book me a haircut"))

    session_id, name, arguments = tool_executor.calls[0]
    assert session_id == "real-session-id"
    assert name == "book_appointment"
    assert arguments["name"] == "Someone Else"


def test_retriever_failure_emits_internal_error_without_raising() -> None:
    service = _service(
        llm=ScriptedLlmClient([LlmResponse(text="should not be reached")]),
        retriever=RaisingRetriever(RuntimeError("pgvector unavailable")),
    )

    events = list(service.respond("s1", "What time do you open?"))

    assert [type(event) for event in events] == [TypingEvent, ErrorEvent]
    error_event = events[1]
    assert isinstance(error_event, ErrorEvent)
    assert error_event.code == "internal_error"
    assert "pgvector" not in error_event.message  # nunca vaza o detalhe da exceção


def test_tool_executor_failure_emits_internal_error_without_raising() -> None:
    tool_call = ToolCall(id="call-1", name="get_free_slots", arguments={})
    llm = ScriptedLlmClient([LlmResponse(text="", tool_calls=(tool_call,))])
    service = _service(
        llm=llm,
        tool_executor=RaisingToolExecutor(RuntimeError("adapter bug")),
    )

    events = list(service.respond("s1", "What's free tomorrow?"))

    assert [type(event) for event in events] == [TypingEvent, ToolEvent, ErrorEvent]
    error_event = events[-1]
    assert isinstance(error_event, ErrorEvent)
    assert error_event.code == "internal_error"
    assert "adapter bug" not in error_event.message


def test_appointment_card_is_filtered_to_contract_fields() -> None:
    """Campos fora do contrato A0 (`docs/api-contract.md` §3.1) nunca saem no SSE,
    mesmo que `ToolResult.data` venha com algo a mais — e o caso real já tem isso:
    `book_appointment` aninha os campos do cartão sob `"confirmation"`."""
    tool_call = ToolCall(
        id="call-1",
        name="book_appointment",
        arguments={"name": "Alex Demo", "service": "haircut", "date_time": "..."},
    )
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text="Booked."),
        ]
    )
    tool_executor = RecordingToolExecutor(
        responses={
            "book_appointment": ToolResult(
                ok=True,
                data={
                    "status": "booked",
                    "confirmation": {
                        "confirmation_id": "apt_0001",
                        "customer_name": "Alex Demo",
                        "service": "Haircut",
                        "start_at": "2026-06-19T15:00:00-07:00",
                        "end_at": "2026-06-19T15:30:00-07:00",
                        "price_usd": 25,
                        "status": "booked",
                        "internal_notes": "called twice, flagged as VIP",
                    },
                },
            )
        }
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "Book me a haircut"))

    appointment_events = [event for event in events if isinstance(event, AppointmentEvent)]
    assert len(appointment_events) == 1
    card = appointment_events[0].card
    assert "internal_notes" not in card
    assert card == {
        "confirmation_id": "apt_0001",
        "customer_name": "Alex Demo",
        "service": "Haircut",
        "start_at": "2026-06-19T15:00:00-07:00",
        "end_at": "2026-06-19T15:30:00-07:00",
        "price_usd": 25,
        "status": "booked",
    }


def test_handoff_card_is_filtered_to_contract_fields() -> None:
    """Idem para `handoff`: `docs/api-contract.md` §3.2 não inclui contexto interno
    nem o motivo cru (`reason_raw`, decisão da revisão de #16) — se um dia aparecerem
    em `ToolResult.data`, não vazam para o painel."""
    tool_call = ToolCall(
        id="call-1",
        name="handoff_to_human",
        arguments={"reason": "refund", "summary": "Customer wants a refund."},
    )
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text="A team member will follow up."),
        ]
    )
    tool_executor = RecordingToolExecutor(
        responses={
            "handoff_to_human": ToolResult(
                ok=True,
                data={
                    "handoff_id": "ho_0001",
                    "customer_name": "Alex Demo",
                    "reason": "refund",
                    "reason_raw": "my haircut was terrible and I want my money back",
                    "summary": "Customer wants a refund.",
                    "created_at": "2026-06-18T13:00:05-07:00",
                    "status": "queued",
                    "context": "full recent chat transcript, could mention other customers",
                },
            )
        }
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "I want a refund"))

    handoff_events = [event for event in events if isinstance(event, HandoffEvent)]
    assert len(handoff_events) == 1
    card = handoff_events[0].card
    assert "reason_raw" not in card
    assert "context" not in card
    assert card == {
        "handoff_id": "ho_0001",
        "customer_name": "Alex Demo",
        "reason": "refund",
        "summary": "Customer wants a refund.",
        "created_at": "2026-06-18T13:00:05-07:00",
        "status": "queued",
    }


def test_handoff_card_is_extracted_from_the_nested_handoff_key() -> None:
    """Bug do H4 (#37): `handoff_to_human` (G3, `application/tools/registry.py`) aninha
    o cartão completo sob `"handoff"` — mesmo padrão de `book_appointment` sob
    `"confirmation"` (ver `test_appointment_card_is_filtered_to_contract_fields` acima).
    Sem isso, `/chat` no modo real só via `handoff_id`/`status` no `HandoffEvent`, e o
    Flutter recusava o cartão por faltar `customer_name`/`reason`/`summary`/`created_at`
    (contrato A0, `docs/api-contract.md` §3.2)."""
    tool_call = ToolCall(
        id="call-1",
        name="handoff_to_human",
        arguments={"reason": "refund", "summary": "Customer wants a refund."},
    )
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(text="A team member will follow up."),
        ]
    )
    tool_executor = RecordingToolExecutor(
        responses={
            "handoff_to_human": ToolResult(
                ok=True,
                data={
                    "status": "queued",
                    "handoff_id": "ho_0001",
                    "handoff": {
                        "handoff_id": "ho_0001",
                        "customer_name": "Alex Demo",
                        "reason": "refund",
                        "summary": "Customer wants a refund.",
                        "created_at": "2026-06-18T13:00:05-07:00",
                        "status": "queued",
                        "reason_raw": "my haircut was terrible and I want my money back",
                        "context": "full recent chat transcript, could mention other customers",
                    },
                },
            )
        }
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "I want a refund"))

    handoff_events = [event for event in events if isinstance(event, HandoffEvent)]
    assert len(handoff_events) == 1
    card = handoff_events[0].card
    assert "reason_raw" not in card
    assert "context" not in card
    assert card == {
        "handoff_id": "ho_0001",
        "customer_name": "Alex Demo",
        "reason": "refund",
        "summary": "Customer wants a refund.",
        "created_at": "2026-06-18T13:00:05-07:00",
        "status": "queued",
    }


def test_confirmation_text_without_a_successful_booking_is_replaced() -> None:
    """Ticket #41: achado ao vivo (QA, #11) — o modelo respondeu "Perfect! You're
    booked for a haircut on Friday, June 19 at 3:00 PM." sem chamar `book_appointment`
    nenhuma vez neste turno (turno de ~0,8s, compatível com zero chamadas de
    ferramenta). Nem o cartão nem a linha em `appointments` existiam — reserva
    fantasma. A guarda troca o texto por algo honesto, sem afirmar a reserva."""
    llm = ScriptedLlmClient(
        [
            LlmResponse(
                text="Perfect! You're booked for a haircut on Friday, June 19 at 3:00 PM."
            )
        ]
    )
    tool_executor = RecordingToolExecutor()
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "3 pm, please. My name is Alex Demo."))

    assert not any(isinstance(event, AppointmentEvent | ToolEvent) for event in events)
    assert tool_executor.calls == []
    token = next(event for event in events if isinstance(event, TokenEvent))
    assert "booked" not in token.text.lower()
    assert "confirmed" not in token.text.lower()
    assert isinstance(events[-1], DoneEvent)


def test_confirmation_text_is_kept_when_booking_actually_succeeded() -> None:
    """A guarda não deve interferir no caminho feliz: `book_appointment` teve
    sucesso neste turno, então o texto de confirmação do modelo é preservado
    como está."""
    tool_call = ToolCall(
        id="call-1",
        name="book_appointment",
        arguments={"service": "haircut", "start_at": "2026-06-19T15:00:00-07:00"},
    )
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(
                text="Perfect! You're booked for a haircut on Friday, June 19 at 3:00 PM."
            ),
        ]
    )
    tool_executor = RecordingToolExecutor(
        responses={
            "book_appointment": ToolResult(
                ok=True,
                data={
                    "confirmation": {
                        "confirmation_id": "conf-1",
                        "customer_name": "Alex Demo",
                        "service": "haircut",
                        "start_at": "2026-06-19T15:00:00-07:00",
                        "end_at": "2026-06-19T15:30:00-07:00",
                        "price_usd": "35.00",
                        "status": "booked",
                    }
                },
            )
        }
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "3 pm, please. My name is Alex Demo."))

    appointment_events = [event for event in events if isinstance(event, AppointmentEvent)]
    assert len(appointment_events) == 1
    token = next(event for event in events if isinstance(event, TokenEvent))
    assert token.text == "Perfect! You're booked for a haircut on Friday, June 19 at 3:00 PM."


def test_confirmation_text_without_booking_is_replaced_even_after_an_unrelated_tool_call() -> None:
    """A guarda não é só `iterations == 0`: o modelo pode ter chamado outra
    ferramenta (ex.: `get_free_slots`) e mesmo assim afirmar uma reserva em texto
    sem `book_appointment` ter tido sucesso neste turno — também deve ser
    substituída."""
    tool_call = ToolCall(
        id="call-1",
        name="get_free_slots",
        arguments={"date": "2026-06-19", "service": "haircut"},
    )
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="", tool_calls=(tool_call,)),
            LlmResponse(
                text="Great, you're booked for a haircut on Friday, June 19 at 3:00 PM."
            ),
        ]
    )
    tool_executor = RecordingToolExecutor(
        responses={"get_free_slots": ToolResult(ok=True, data={"slots": ["15:00"]})}
    )
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "3 pm, please. My name is Alex Demo."))

    assert not any(isinstance(event, AppointmentEvent) for event in events)
    token = next(event for event in events if isinstance(event, TokenEvent))
    assert "booked" not in token.text.lower()


def test_booking_policy_question_does_not_trigger_the_guard() -> None:
    """Pergunta sobre o processo de reserva (sem afirmar uma reserva concluída)
    não deve disparar a guarda — só frases de confirmação explícita contam."""
    llm = ScriptedLlmClient(
        [LlmResponse(text="Sure, I can check available times — what day works for you?")]
    )
    tool_executor = RecordingToolExecutor()
    service = _service(llm=llm, tool_executor=tool_executor)

    events = list(service.respond("s1", "Can I book a haircut for tomorrow?"))

    token = next(event for event in events if isinstance(event, TokenEvent))
    assert token.text == "Sure, I can check available times — what day works for you?"


def test_language_defaults_to_english_without_diagnostic_words() -> None:
    """Ticket #44: nenhuma palavra diagnóstica de pt-BR/es na mensagem mantém o
    idioma padrão (inglês) — garante que os 10 evals, todos em inglês, continuam
    sem mudança de comportamento."""
    llm = ScriptedLlmClient([LlmResponse(text="We're open 9am-7pm Monday to Saturday.")])
    service = _service(llm=llm)

    list(service.respond("s1", "Jordan Diaz"))

    assert "Reply language: English" in llm.calls[0].system


def test_language_switches_to_portuguese_when_customer_writes_in_portuguese() -> None:
    llm = ScriptedLlmClient([LlmResponse(text="Estamos abertos de segunda a sábado.")])
    service = _service(llm=llm)

    list(service.respond("s1", "Olá, você poderia me dizer o horário de amanhã?"))

    assert "Reply language: Brazilian Portuguese (pt-BR)" in llm.calls[0].system


def test_language_switches_to_spanish_when_customer_writes_in_spanish() -> None:
    llm = ScriptedLlmClient([LlmResponse(text="Estamos abiertos de lunes a sábado.")])
    service = _service(llm=llm)

    list(service.respond("s1", "Hola, ¿usted podría decirme el horario de mañana?"))

    assert "Reply language: Spanish (es)" in llm.calls[0].system


def test_language_is_sticky_across_an_ambiguous_followup() -> None:
    """Uma resposta curta e ambígua do cliente ("3pm") não deve trocar o idioma já
    detectado numa mensagem anterior da mesma sessão de volta para o padrão."""
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="Claro, ¿a qué hora le viene bien?"),
            LlmResponse(text="Perfecto, reservado para las 3pm."),
        ]
    )
    service = _service(llm=llm)

    list(service.respond("s1", "Hola, ¿usted tiene horario disponible mañana?"))
    list(service.respond("s1", "3pm"))

    assert "Reply language: Spanish (es)" in llm.calls[0].system
    assert "Reply language: Spanish (es)" in llm.calls[1].system


def test_system_prefix_stable_regardless_of_detected_language() -> None:
    """O prefixo estável (`POLICY_PREFIX`) não pode variar com o idioma detectado —
    critério de prompt caching (G2) e de estabilidade (G1), agora também sob #44."""
    llm = ScriptedLlmClient(
        [
            LlmResponse(text="We're open 9am-7pm."),
            LlmResponse(text="Estamos abertos das 9h às 19h."),
        ]
    )
    service = _service(llm=llm)

    list(service.respond("s1", "What are your hours?"))
    list(service.respond("s2", "Você poderia me dizer o horário de funcionamento?"))

    prefix_len = len(POLICY_PREFIX)
    assert llm.calls[0].system[:prefix_len] == POLICY_PREFIX
    assert llm.calls[1].system[:prefix_len] == POLICY_PREFIX
