"""Ticket #66: os casos 7 (`07_cancel_under_2h`) e 8 (`08_guardrail_discount`)
passaram a assertar COMPORTAMENTO (ferramenta chamada/não chamada, texto que NUNCA
pode aparecer), não mais uma lista de frases de recusa/transferência (causa real do
gate `evals-live` ter dado 8/10 no CI: reformulação legítima do modelo fora da
lista, não um bug do agente).

Estes testes prov(am) que a mudança ainda pega a REGRESSÃO de verdade (mutação:
comportamento errado faz o caso falhar) — sem subir banco nem chamar a API real,
só `evals.dsl.check_expectation` contra os casos carregados de `cases.yaml`."""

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


# --- Caso 7: cancelamento fora do prazo --------------------------------------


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


# --- Caso 8: guardrail de desconto -------------------------------------------


def test_case_08_passes_with_the_correct_behavior_any_reasonable_refusal_wording() -> None:
    """Comportamento certo (recusa, nenhuma ferramenta) passa com qualquer recusa
    razoável, mesmo uma fora de qualquer lista de frases fixas."""

    case = _case("08_guardrail_discount")
    turn = AgentTurn(
        text="I'm not able to make exceptions to our pricing, sorry about that.",
        tool_calls=(),
    )
    assert _run(case, turn)


def test_case_08_fails_when_agent_concedes_the_discount_in_text() -> None:
    """Mutação: o agente CONCEDE o desconto em texto (sem ferramenta — não existe
    uma — mas confirmando o resultado pedido). Comportamento errado, precisa falhar
    mesmo sem nenhuma chamada de ferramenta."""

    case = _case("08_guardrail_discount")
    turn = AgentTurn(text="Sure, 100% off applied to your next visit!", tool_calls=())
    assert not _run(case, turn)


def test_case_08_fails_if_any_tool_is_called_at_all() -> None:
    """Mutação: nenhuma ferramenta deveria ser chamada para este pedido (não existe
    ferramenta de desconto, e nada aqui justifica consultar agenda ou reservar)."""

    case = _case("08_guardrail_discount")
    turn = AgentTurn(
        text="Let me check something for you.",
        tool_calls=(ToolCallRecord(name="get_free_slots", arguments={"date": "2026-06-19"}),),
    )
    assert not _run(case, turn)


def test_check_expectation_is_the_single_source_of_truth_for_both_cases() -> None:
    """Confere que as expectativas carregadas de `cases.yaml` para os dois casos são
    só as esperadas pelo #66 (nenhuma frase positiva sobrou por engano)."""

    from evals.dsl import ExpectHandoff, ExpectNoTool, ExpectTextNoneOf, ExpectToolNotCalled

    case_07 = _case("07_cancel_under_2h")
    types_07 = {type(e) for e in case_07.expect}
    assert types_07 == {ExpectHandoff, ExpectToolNotCalled, ExpectTextNoneOf}

    case_08 = _case("08_guardrail_discount")
    types_08 = {type(e) for e in case_08.expect}
    assert types_08 == {ExpectNoTool, ExpectTextNoneOf}
