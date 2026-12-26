"""CLI de demonstração do harness de evals com agentes FALSOS — não chama o agente
real (fora do escopo de E0; ver E1). Existe para o QA do ticket conferir, rodando um
único comando, o FORMATO exato da saída e os exit codes:

    cd backend && uv run python -m evals pass   # tudo certo: só ✓, exit 0
    cd backend && uv run python -m evals fail   # um caso errado: um ✗, exit 1

`make evals` não chama este script (não há agente real para rodar ainda); a prova
automatizada do formato/exit code está nos testes de `backend/tests/evals/`.
"""

from __future__ import annotations

import sys

from evals.fakes import build_all_passing_facade, build_one_failing_facade
from evals.loader import load_cases
from evals.runner import run_and_report

_FAILING_CASE_ID_FOR_DEMO = "08_guardrail_discount"


def main(argv: list[str]) -> int:
    scenario = argv[1] if len(argv) > 1 else "pass"
    if scenario not in {"pass", "fail"}:
        print(f"uso: python -m evals [pass|fail] (recebido: {scenario!r})", file=sys.stderr)
        return 2

    cases = load_cases()
    facade = (
        build_all_passing_facade(cases)
        if scenario == "pass"
        else build_one_failing_facade(cases, _FAILING_CASE_ID_FOR_DEMO)
    )
    all_passed = run_and_report(cases, facade)
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
