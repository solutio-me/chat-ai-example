"""Prova, num PROCESSO de verdade (não só o valor de retorno em memória), que
`python -m evals pass` sai com código 0 e `python -m evals fail` sai com código 1 —
o critério de aceite "provar... exit code" do ticket E0, literalmente."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[2]


def _run_cli(scenario: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "evals", scenario],
        cwd=_BACKEND_DIR,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_pass_scenario_exits_zero_with_only_check_marks() -> None:
    result = _run_cli("pass")

    assert result.returncode == 0, result.stdout + result.stderr
    lines = result.stdout.strip().splitlines()
    assert lines[-1] == "All checks passed"
    assert "\u2717" not in result.stdout


def test_fail_scenario_exits_one_with_a_fail_mark() -> None:
    result = _run_cli("fail")

    assert result.returncode == 1, result.stdout + result.stderr
    lines = result.stdout.strip().splitlines()
    assert lines[-1] == "Some checks failed"
    assert "\u2717" in result.stdout
