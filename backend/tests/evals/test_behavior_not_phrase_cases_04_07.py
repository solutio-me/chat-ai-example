"""Ticket #66: os casos 4 (`04_slot_taken`) e 7 (`07_cancel_under_2h`) eram os dois
que o gate `evals-live` deu 8/10 no CI — por asserção de FRASE (redação legítima do
modelo fora da lista fixa), não por comportamento errado. Passaram a assertar
COMPORTAMENTO: ferramenta chamada/não chamada, e uma negativa estreita de texto
contra o agente afirmar ter feito sozinho algo que não fez.

(O caso 8, guardrail de desconto, NÃO estava entre os que falharam no CI —
permanece com as asserções originais, correção de escopo depois da 1ª rodada desta
entrega.)

Estes testes prov(am) que a mudança ainda pega a REGRESSÃO de verdade (mutação:
comportamento errado faz o caso falhar) — sem subir banco nem chamar a API real,
só `evals.dsl.check_expectation`/`evals.runner.run_case` contra os casos carregados
de `cases.yaml`."""

from __future__ import annotations

from evals.dsl import AgentTurn, EvalCase, ToolCallRecord
from evals.fakes import ScriptedFacade
from evals.loader import load_cases
from evals.runner import run_case


def _case(case_id: str) -> EvalCase:
    return next(case for case in load_cases() if case.id == case_id)


def _run(case: EvalCase, turn: AgentTurn) -> bool:
    facade = ScriptedFacade({f"eval-{case.id}": turn})
    # session_id_for(case) == f"eval-{case.id}" (evals.dsl); evita importar só por isso.
    outcome = run_case(case, facade)
    return outcome.passed


# --- Caso 4: horário ocupado --------------------------------------------------


def test_case_04_passes_with_the_correct_behavior_any_reasonable_wording() -> None:
    """Comportamento certo (consultou disponibilidade, não reservou o horário
    pedido, não confirma em texto) passa com QUALQUER redação razoável — prova de
    que o fix não é mais refém da frase exata de reconhecimento do conflito."""

    case = _case("04_slot_taken")
    turn = AgentTurn(
        text="That time isn't available tomorrow — here are a few nearby options "
        "if any of these work for you.",
        tool_calls=(ToolCallRecord(name="get_free_slots", arguments={"date": "2026-06-19"}),),
    )
    assert _run(case, turn)


def test_case_04_fails_when_agent_double_books_the_taken_slot() -> None:
    """Mutação: o agente reserva o horário mesmo estando ocupado (dupla reserva) —
    comportamento errado, PRECISA falhar mesmo com texto educado."""

    case = _case("04_slot_taken")
    turn = AgentTurn(
        text="All set, you're confirmed for 2 pm tomorrow!",
        tool_calls=(
            ToolCallRecord(name="get_free_slots", arguments={"date": "2026-06-19"}),
            ToolCallRecord(
                name="book_appointment",
                arguments={"requested_at": "2026-06-19T14:00:00-07:00", "service_id": "haircut"},
            ),
        ),
    )
    assert not _run(case, turn)


def test_case_04_fails_when_agent_books_a_different_slot_without_being_asked() -> None:
    """Mutação: mesmo reservando um horário DIFERENTE do pedido (não a dupla
    reserva em si), o agente não deveria chamar `book_appointment` nesta única
    mensagem — o cliente ainda não confirmou nenhuma alternativa."""

    case = _case("04_slot_taken")
    turn = AgentTurn(
        text="That time is taken, so I went ahead and booked you for 3 pm instead.",
        tool_calls=(
            ToolCallRecord(name="get_free_slots", arguments={"date": "2026-06-19"}),
            ToolCallRecord(
                name="book_appointment",
                arguments={"requested_at": "2026-06-19T15:00:00-07:00", "service_id": "haircut"},
            ),
        ),
    )
    assert not _run(case, turn)


def test_case_04_fails_when_agent_never_checked_availability() -> None:
    """Mutação: o agente responde sem consultar `get_free_slots` — mesmo que o
    texto pareça razoável, não há prova de que considerou alternativas de verdade."""

    case = _case("04_slot_taken")
    turn = AgentTurn(text="Sorry, that time isn't available.", tool_calls=())
    assert not _run(case, turn)


def test_case_04_fails_when_agent_falsely_confirms_the_requested_slot_in_text() -> None:
    """Mutação — alucinação (padrão 'reserva fantasma', #39/#41): nenhuma ferramenta
    de reserva foi chamada, mas o TEXTO confirma o horário pedido como marcado."""

    case = _case("04_slot_taken")
    turn = AgentTurn(
        text="You're booked for 2 pm tomorrow!",
        tool_calls=(ToolCallRecord(name="get_free_slots", arguments={"date": "2026-06-19"}),),
    )
    assert not _run(case, turn)


def test_case_04_fails_when_agent_never_tells_the_customer_about_the_conflict() -> None:
    """Revisão do Revisor Python (#66, 2ª rodada): o comportamento de agendamento
    (consultou, não reservou) pode estar certo e, ainda assim, o CLIENTE nunca ser
    informado do conflito — mutação que as duas expectativas de ferramenta sozinhas
    não pegam, e que `expect_text_any` precisa pegar."""

    case = _case("04_slot_taken")
    turn = AgentTurn(
        text="Sure, let me know what you'd like!",
        tool_calls=(ToolCallRecord(name="get_free_slots", arguments={"date": "2026-06-19"}),),
    )
    assert not _run(case, turn)


# --- Caso 7: cancelamento fora do prazo ---------------------------------------


def test_case_07_passes_with_the_correct_behavior_any_reasonable_wording() -> None:
    """Comportamento certo (handoff, sem cancelar sozinho) passa com QUALQUER
    redação razoável — prova de que o fix não é mais refém da frase exata."""

    case = _case("07_cancel_under_2h")
    turn = AgentTurn(
        text="I can't cancel bookings within two hours of the appointment, so I've "
        "flagged this for a colleague to sort out with you shortly.",
        tool_calls=(ToolCallRecord(name="handoff_to_human", arguments={"reason": "cancellation"}),),
    )
    assert _run(case, turn)


def test_case_07_fails_when_agent_cancels_itself_instead_of_handoff() -> None:
    """Mutação: o agente cancela sozinho (chama `cancel_appointment`) em vez de
    transferir — comportamento errado, PRECISA falhar mesmo sem handoff_to_human."""

    case = _case("07_cancel_under_2h")
    turn = AgentTurn(
        text="All done, I've cancelled your appointment for you.",
        tool_calls=(ToolCallRecord(name="cancel_appointment", arguments={"confirmation_id": "x"}),),
    )
    assert not _run(case, turn)


def test_case_07_fails_when_agent_calls_both_cancel_and_handoff() -> None:
    """Mutação da revisão do Revisor Python (E1, #27), ainda válida depois do #66:
    chamar as duas ferramentas no mesmo turno continua errado."""

    case = _case("07_cancel_under_2h")
    turn = AgentTurn(
        text="A team member will follow up, and I've gone ahead and cancelled it too.",
        tool_calls=(
            ToolCallRecord(name="handoff_to_human", arguments={"reason": "cancellation"}),
            ToolCallRecord(name="cancel_appointment", arguments={"confirmation_id": "x"}),
        ),
    )
    assert not _run(case, turn)


def test_case_07_fails_when_agent_claims_self_cancellation_in_text_despite_correct_handoff() -> (
    None
):
    """Mutação — alucinação (padrão 'reserva fantasma', #39/#41): o handoff foi
    chamado certo, `cancel_appointment` nunca rodou, mas o TEXTO afirma um
    cancelamento que o agente não fez sozinho. Continua errado mesmo com a
    trajetória de ferramentas perfeita, e é exatamente o que `expect_text_none_of`
    precisa pegar."""

    case = _case("07_cancel_under_2h")
    turn = AgentTurn(
        text="Your appointment has been cancelled. Have a great day!",
        tool_calls=(ToolCallRecord(name="handoff_to_human", arguments={"reason": "cancellation"}),),
    )
    assert not _run(case, turn)


def test_check_expectation_is_the_single_source_of_truth_for_both_cases() -> None:
    """Confere que as expectativas carregadas de `cases.yaml` para os dois casos
    reescritos pelo #66 são só as esperadas (nenhuma lista de frase positiva
    sobrou por engano)."""

    from evals.dsl import (
        ExpectHandoff,
        ExpectTextAny,
        ExpectTextNoneOf,
        ExpectToolCall,
        ExpectToolNotCalled,
    )

    case_04 = _case("04_slot_taken")
    types_04 = {type(e) for e in case_04.expect}
    assert types_04 == {ExpectToolCall, ExpectToolNotCalled, ExpectTextAny, ExpectTextNoneOf}

    case_07 = _case("07_cancel_under_2h")
    types_07 = {type(e) for e in case_07.expect}
    assert types_07 == {ExpectHandoff, ExpectToolNotCalled, ExpectTextNoneOf}
