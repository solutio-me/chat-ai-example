"""Config compartilhada da suíte: registra e filtra o marcador `slow`.

Um teste `@pytest.mark.slow` usa o modelo de embeddings de verdade (precisa do cache
preenchido por `make models`) e não roda em `pytest`/`make test` comuns — só com
`pytest --runslow` (alvo `make backend-test-slow`). Receita oficial do próprio pytest
("Marking test functions with attributes").
"""

from __future__ import annotations

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--runslow",
        action="store_true",
        default=False,
        help="roda também os testes marcados @pytest.mark.slow (modelo de embeddings real)",
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "slow: teste real e lento (modelo de verdade; precisa de `make models`)"
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--runslow"):
        return
    skip_slow = pytest.mark.skip(reason="precisa de --runslow (modelo de embeddings real)")
    for item in items:
        if "slow" in item.keywords:
            item.add_marker(skip_slow)
