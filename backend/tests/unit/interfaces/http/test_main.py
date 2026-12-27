"""Testes de `main._ping_database` (revisão do #22, item 4; decisão do PM): decide de
verdade o campo `db` de `GET /health`, sem precisar de um terceiro valor fora do
contrato (`docs/api-contract.md` §9 só permite "ok"/"down").
"""

from __future__ import annotations

from barber_demo.interfaces.http.main import _ping_database


def test_ping_database_returns_false_for_an_unreachable_host() -> None:
    # Porta improvável de ter algo escutando, timeout curto embutido na função: não
    # deve travar o teste mesmo sem rede.
    assert _ping_database("postgresql://demo:x@127.0.0.1:1/nope") is False
