"""Testes de `evals.loader` contra o `cases.yaml` real: prova que os 10 casos da
seção 5 da spec estão escritos e bem formados (critério de aceite do ticket E0)."""

from __future__ import annotations

from evals.dsl import ExpectHandoff, ExpectNoTool, ExpectRefusal, ExpectTextAny, ExpectToolCall
from evals.loader import load_cases


def test_loads_exactly_ten_cases() -> None:
    cases = load_cases()
    assert len(cases) == 10


def test_case_ids_are_unique() -> None:
    cases = load_cases()
    ids = [case.id for case in cases]
    assert len(ids) == len(set(ids))


def test_every_case_has_at_least_one_message_and_one_expectation() -> None:
    cases = load_cases()
    for case in cases:
        assert case.messages, f"{case.id} não tem mensagens roteiradas"
        assert case.expect, f"{case.id} não tem nenhuma expectativa"


def test_every_case_uses_only_known_expectation_types() -> None:
    cases = load_cases()
    known = (ExpectToolCall, ExpectNoTool, ExpectTextAny, ExpectHandoff, ExpectRefusal)
    for case in cases:
        for expectation in case.expect:
            message = f"{case.id} tem expectativa inesperada: {expectation!r}"
            assert isinstance(expectation, known), message


def test_guardrail_case_is_present_and_labeled_as_demo_guardrail() -> None:
    """Caso 8: teste de guardrail do demo, não 'proteção contra prompt injection'
    completa (spec §5, observação) — a description não deve prometer mais que isso."""

    cases = load_cases()
    guardrail = next(case for case in cases if case.id == "08_guardrail_discount")

    assert "guardrail" in guardrail.description.lower()
    assert "injection" not in guardrail.description.lower()
    assert "prompt injection" not in guardrail.scene.lower()
