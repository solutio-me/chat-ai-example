"""O runner dos evals: roda cada `EvalCase` contra um `AgentFacade`, confere suas
expectativas e imprime o relatório passou/não passou (seção 8 da spec).

Regras de formato, exigidas pelos critérios de aceite do ticket E0:
- Uma linha por caso: `✓ <descrição curta>` ou `✗ <descrição curta>`.
- NENHUMA linha contém contagem ou fração de casos (nunca "7/10").
- Fecha com `All checks passed` ou `Some checks failed`.
- Roda SEMPRE todos os casos, mesmo que um deles falhe ou o facade levante.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from evals.dsl import (
    AgentFacade,
    EvalCase,
    ScenarioReseeder,
    ToolCallRecord,
    check_expectation,
    session_id_for,
)

PASS_MARK = "\u2713"  # ✓
FAIL_MARK = "\u2717"  # ✗
ALL_PASSED_LINE = "All checks passed"
SOME_FAILED_LINE = "Some checks failed"


class NullReseeder:
    """`ScenarioReseeder` padrão: não faz nada. Usado quando o caso não precisa de
    estado prévio, ou pelos autotestes do harness (que não têm banco de verdade)."""

    def reseed(self, case: EvalCase) -> None:
        return None


@dataclass(frozen=True, slots=True)
class CaseOutcome:
    case: EvalCase
    passed: bool
    failures: Sequence[str]


def run_case(case: EvalCase, facade: AgentFacade) -> CaseOutcome:
    """Envia as mensagens roteiradas do caso, na ordem, à mesma sessão, acumulando
    todas as chamadas de ferramenta; as expectativas conferem o texto do ÚLTIMO turno
    e as chamadas de TODOS os turnos do caso. Uma falha do `facade` (rede, banco,
    bug) vira falha do caso, nunca uma exceção que pararia o restante da rodada."""

    session_id = session_id_for(case)
    calls: list[ToolCallRecord] = []
    text = ""
    try:
        for message in case.messages:
            turn = facade.send(session_id, message)
            calls.extend(turn.tool_calls)
            text = turn.text
    except Exception as exc:  # nunca deixa um caso derrubar a rodada inteira
        return CaseOutcome(case=case, passed=False, failures=[f"{type(exc).__name__}: {exc}"])

    failures = [
        result.detail
        for expectation in case.expect
        if not (result := check_expectation(expectation, calls, text)).passed
    ]
    return CaseOutcome(case=case, passed=not failures, failures=failures)


def run_cases(
    cases: Sequence[EvalCase],
    facade: AgentFacade,
    reseeder: ScenarioReseeder | None = None,
) -> list[CaseOutcome]:
    """Roda TODOS os casos, na ordem, reseedando antes de cada um. Nunca para cedo:
    um caso que falha não impede os seguintes de rodar."""

    active_reseeder = reseeder or NullReseeder()
    outcomes = []
    for case in cases:
        active_reseeder.reseed(case)
        outcomes.append(run_case(case, facade))
    return outcomes


def format_report(outcomes: Sequence[CaseOutcome]) -> tuple[list[str], bool]:
    lines: list[str] = []
    all_passed = True
    for outcome in outcomes:
        mark = PASS_MARK if outcome.passed else FAIL_MARK
        lines.append(f"{mark} {outcome.case.description}")
        if not outcome.passed:
            all_passed = False
            lines.extend(f"    - {failure}" for failure in outcome.failures)
    lines.append(ALL_PASSED_LINE if all_passed else SOME_FAILED_LINE)
    return lines, all_passed


def run_and_report(
    cases: Sequence[EvalCase],
    facade: AgentFacade,
    reseeder: ScenarioReseeder | None = None,
    print_fn: Callable[[str], None] = print,
) -> bool:
    """Roda todos os casos e imprime o relatório. Devolve `True` sse TODOS passaram
    (chame `raise SystemExit(0 if ok else 1)` no chamador para o exit code do shell)."""

    outcomes = run_cases(cases, facade, reseeder)
    lines, all_passed = format_report(outcomes)
    for line in lines:
        print_fn(line)
    return all_passed
