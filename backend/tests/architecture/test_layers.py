"""Prova que os dois contratos do import-linter (`pyproject.toml`) estão ativos:
(1) `domain` importando `infrastructure` quebra o contrato de camadas (`layers`);
(2) `domain` importando um pacote de framework (`psycopg`) quebra o contrato
`forbidden`, mesmo sem envolver nenhuma outra camada do projeto. Não testa lógica de
negócio.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_DOMAIN_DIR = _BACKEND_ROOT / "src" / "barber_demo" / "domain"
_VIOLATION_FILE = _DOMAIN_DIR / "_lint_violation_tmp.py"
_FORBIDDEN_VIOLATION_FILE = _DOMAIN_DIR / "_lint_violation_forbidden_tmp.py"
_LANGCHAIN_VIOLATION_FILE = _DOMAIN_DIR / "_lint_violation_langchain_tmp.py"


def _lint_imports_command() -> list[str]:
    """Acha o executável `lint-imports` do import-linter no mesmo venv do teste.

    Se não existir, o teste FALHA (não pula): ele é a prova do critério de aceite do
    ticket, e um `skip` silencioso deixaria o contrato passar sem nunca ser checado.
    """
    on_path = shutil.which("lint-imports")
    if on_path:
        return [on_path]
    candidate = Path(sys.executable).parent / "lint-imports"
    if candidate.exists():
        return [str(candidate)]
    pytest.fail(
        "lint-imports não encontrado no venv deste teste. "
        "Rode `make backend-install` (ou `uv sync --all-groups` em backend/) antes de testar.",
        pytrace=False,
    )


def _run_import_linter() -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [*_lint_imports_command(), "pyproject.toml"],
        cwd=_BACKEND_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.fixture(autouse=True)
def _no_orphan_violation_file() -> None:
    """Remove um arquivo de violação órfão de uma execução anterior interrompida.

    Sem isso, um processo morto no meio de um teste abaixo deixaria o arquivo para trás
    e travaria toda execução futura (o teste limpa no `finally`, mas só se chegar lá).
    """
    _VIOLATION_FILE.unlink(missing_ok=True)
    _FORBIDDEN_VIOLATION_FILE.unlink(missing_ok=True)
    _LANGCHAIN_VIOLATION_FILE.unlink(missing_ok=True)


def test_clean_architecture_contract_passes_on_the_real_codebase() -> None:
    result = _run_import_linter()
    assert result.returncode == 0, result.stdout + result.stderr


def test_domain_importing_infrastructure_breaks_the_lint() -> None:
    _VIOLATION_FILE.write_text(
        "# Arquivo temporário: domain importando infrastructure, violação proposital.\n"
        "from barber_demo.infrastructure.config import Settings  # noqa: F401\n"
    )
    try:
        result = _run_import_linter()
    finally:
        _VIOLATION_FILE.unlink(missing_ok=True)

    assert result.returncode != 0, "import-linter deveria falhar com domain -> infrastructure"
    assert "domain" in result.stdout.lower()


def test_domain_importing_a_framework_package_breaks_the_lint() -> None:
    _FORBIDDEN_VIOLATION_FILE.write_text(
        "# Arquivo temporário: domain importando um pacote de framework, violação proposital.\n"
        "import psycopg  # noqa: F401\n"
    )
    try:
        result = _run_import_linter()
    finally:
        _FORBIDDEN_VIOLATION_FILE.unlink(missing_ok=True)

    assert result.returncode != 0, "import-linter deveria falhar com domain -> psycopg"
    assert "domain" in result.stdout.lower()


def test_domain_importing_langchain_breaks_the_lint() -> None:
    """`forbidden_modules` é mantida à mão: prova que `langchain_core` está nela,
    mesmo que o SDK de tool-use próprio (D3) seja trocado por LangChain atrás do
    port (ticket L2, #61) — domain e application continuam sem poder importá-lo.
    """
    _LANGCHAIN_VIOLATION_FILE.write_text(
        "# Arquivo temporário: domain importando langchain_core, violação proposital.\n"
        "import langchain_core  # noqa: F401\n"
    )
    try:
        result = _run_import_linter()
    finally:
        _LANGCHAIN_VIOLATION_FILE.unlink(missing_ok=True)

    assert result.returncode != 0, "import-linter deveria falhar com domain -> langchain_core"
    assert "domain" in result.stdout.lower()
