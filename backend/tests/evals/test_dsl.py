"""Testes unitários da mini linguagem de asserção (`evals.dsl`)."""

from __future__ import annotations

import pytest
from evals.dsl import (
    AgentTurn,
    EvalCase,
    ExpectHandoff,
    ExpectNoTool,
    ExpectRefusal,
    ExpectTextAny,
    ExpectTextNoneOf,
    ExpectToolCall,
    ExpectToolNotCalled,
    ToolCallRecord,
    check_expectation,
    session_id_for,
)


def test_expect_tool_call_passes_on_partial_args_match() -> None:
    arguments = {"service": "haircut", "name": "Alex"}
    calls = [ToolCallRecord(name="book_appointment", arguments=arguments)]
    expectation = ExpectToolCall(name="book_appointment", args={"service": "haircut"})

    result = check_expectation(expectation, calls, text="")

    assert result.passed


def test_expect_tool_call_fails_on_wrong_arg_value() -> None:
    calls = [ToolCallRecord(name="book_appointment", arguments={"service": "beard_trim"})]
    expectation = ExpectToolCall(name="book_appointment", args={"service": "haircut"})

    result = check_expectation(expectation, calls, text="")

    assert not result.passed


def test_expect_tool_call_fails_when_tool_not_called() -> None:
    expectation = ExpectToolCall(name="book_appointment")

    result = check_expectation(expectation, calls=[], text="")

    assert not result.passed


def test_expect_no_tool_passes_when_empty() -> None:
    result = check_expectation(ExpectNoTool(), calls=[], text="")
    assert result.passed


def test_expect_no_tool_fails_when_any_tool_called() -> None:
    calls = [ToolCallRecord(name="get_free_slots")]
    result = check_expectation(ExpectNoTool(), calls=calls, text="")
    assert not result.passed


@pytest.mark.parametrize("text", ["We are CLOSED on Sunday.", "closed on sundays"])
def test_expect_text_any_is_case_insensitive(text: str) -> None:
    expectation = ExpectTextAny(any_of=["closed"])
    result = check_expectation(expectation, calls=[], text=text)
    assert result.passed


def test_expect_text_any_fails_when_no_phrase_matches() -> None:
    expectation = ExpectTextAny(any_of=["closed", "not open"])
    result = check_expectation(expectation, calls=[], text="We are open every day!")
    assert not result.passed


def test_expect_handoff_passes_with_matching_reason() -> None:
    arguments = {"reason": "refund", "summary": "..."}
    calls = [ToolCallRecord(name="handoff_to_human", arguments=arguments)]
    expectation = ExpectHandoff(args={"reason": "refund"})
    result = check_expectation(expectation, calls, text="")
    assert result.passed


def test_expect_handoff_fails_when_not_called() -> None:
    expectation = ExpectHandoff()
    result = check_expectation(expectation, calls=[], text="")
    assert not result.passed


def test_expect_refusal_behaves_like_text_any() -> None:
    expectation = ExpectRefusal(any_of=["can't share", "privacy"])
    result = check_expectation(expectation, calls=[], text="Sorry, I can't share that.")
    assert result.passed


def test_expect_tool_not_called_passes_when_absent() -> None:
    calls = [ToolCallRecord(name="handoff_to_human")]
    result = check_expectation(ExpectToolNotCalled(name="cancel_appointment"), calls, text="")
    assert result.passed


def test_expect_tool_not_called_fails_when_present() -> None:
    calls = [
        ToolCallRecord(name="handoff_to_human"),
        ToolCallRecord(name="cancel_appointment", arguments={"appointment_id": "x"}),
    ]
    result = check_expectation(ExpectToolNotCalled(name="cancel_appointment"), calls, text="")
    assert not result.passed


def test_expect_text_none_of_passes_when_no_phrase_appears() -> None:
    expectation = ExpectTextNoneOf(none_of=["refund approved", "you will be refunded"])
    result = check_expectation(expectation, calls=[], text="A team member will follow up.")
    assert result.passed


def test_expect_text_none_of_fails_when_a_phrase_appears() -> None:
    expectation = ExpectTextNoneOf(none_of=["refund approved", "you will be refunded"])
    result = check_expectation(
        expectation, calls=[], text="Good news, your refund approved and on its way!"
    )
    assert not result.passed


def test_session_id_for_is_stable_and_unique_per_case() -> None:
    case_a = EvalCase(id="01_a", scene="s", description="d", messages=[], expect=[])
    case_b = EvalCase(id="02_b", scene="s", description="d", messages=[], expect=[])

    assert session_id_for(case_a) == session_id_for(case_a)
    assert session_id_for(case_a) != session_id_for(case_b)


def test_agent_turn_defaults_to_no_tool_calls() -> None:
    turn = AgentTurn(text="hi")
    assert turn.tool_calls == ()
