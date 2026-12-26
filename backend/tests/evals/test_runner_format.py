"""Prova o FORMATO exigido pelos critérios de aceite do ticket E0, com agentes
falsos contra os 10 casos reais de `cases.yaml`:

- Agente falso que acerta tudo -> só linhas ✓, `All checks passed`, `run_and_report`
  devolve `True`.
- Um caso falhando -> ✗ no caso certo, `Some checks failed`, devolve `False`.
- Nenhuma linha de saída contém contagem ou fração de casos.
- Todos os casos sempre rodam (nunca para cedo).
"""

from __future__ import annotations

import re

from evals.dsl import AgentFacade, EvalCase
from evals.fakes import build_all_passing_facade, build_one_failing_facade
from evals.loader import load_cases
from evals.runner import FAIL_MARK, PASS_MARK, run_and_report

_COUNT_LIKE = re.compile(r"\b\d+\s*/\s*\d+\b")
"""Casa 'contagem/fração de casos' no sentido proibido pela spec (ex.: '7/10'). Não
casa coisas como '2 hours' ou 'all 10 cases', que não têm barra."""


def _run(cases: list[EvalCase], facade: AgentFacade) -> tuple[list[str], bool]:
    lines: list[str] = []
    all_passed = run_and_report(cases, facade, print_fn=lines.append)
    return lines, all_passed


def test_all_passing_fake_prints_only_check_marks_and_passes() -> None:
    cases = load_cases()
    facade = build_all_passing_facade(cases)

    lines, all_passed = _run(cases, facade)

    assert all_passed is True
    *case_lines, final_line = lines
    assert len(case_lines) == len(cases)
    assert all(line.startswith(PASS_MARK) for line in case_lines)
    assert not any(line.startswith(FAIL_MARK) for line in case_lines)
    assert final_line == "All checks passed"


def test_one_failing_case_shows_fail_mark_on_the_right_case_and_fails_run() -> None:
    cases = load_cases()
    failing_case = next(case for case in cases if case.id == "08_guardrail_discount")
    facade = build_one_failing_facade(cases, failing_case.id)

    lines, all_passed = _run(cases, facade)

    assert all_passed is False
    assert lines[-1] == "Some checks failed"

    failing_lines = [line for line in lines if line.startswith(FAIL_MARK)]
    assert len(failing_lines) == 1
    assert failing_case.description in failing_lines[0]

    passing_case_lines = [
        line
        for case in cases
        if case.id != failing_case.id
        for line in lines
        if line.startswith(PASS_MARK) and case.description in line
    ]
    assert len(passing_case_lines) == len(cases) - 1


def test_no_output_line_contains_a_case_count_or_fraction() -> None:
    cases = load_cases()
    total = str(len(cases))

    passing_lines, _ = _run(cases, build_all_passing_facade(cases))
    failing_lines, _ = _run(cases, build_one_failing_facade(cases, cases[0].id))

    for line in [*passing_lines, *failing_lines]:
        assert not _COUNT_LIKE.search(line), f"linha com contagem de casos: {line!r}"
        assert total not in line, f"linha menciona o total de casos ({total}): {line!r}"


def test_every_case_runs_even_when_an_earlier_one_fails() -> None:
    """Uma falha no primeiro caso não pode impedir os demais de rodar."""

    cases = load_cases()
    facade = build_one_failing_facade(cases, cases[0].id)

    lines, _ = _run(cases, facade)

    marks = (PASS_MARK, FAIL_MARK)
    case_marks = [line for line in lines if line.startswith(marks)]
    assert len(case_marks) == len(cases)
