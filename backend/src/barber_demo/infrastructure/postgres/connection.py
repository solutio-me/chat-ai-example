"""Pool de conexões Postgres compartilhado pelos adaptadores deste pacote.

Construído uma vez na composição do processo (a partir de `Settings.database_url`,
B0) e injetado em cada repositório/adaptador — nenhum deles lê variável de ambiente
ou abre conexão sozinho.
"""

from __future__ import annotations

from psycopg_pool import ConnectionPool


def build_pool(database_url: str, *, min_size: int = 1, max_size: int = 5) -> ConnectionPool:
    """Cria e abre um pool de conexões para `database_url`.

    `open=True`: conecta já na criação, para falhar cedo (banco fora do ar vira erro
    na composição do processo, não no primeiro request) — aceitável aqui porque o pool
    nasce uma única vez, fora de qualquer caminho de request.
    """
    return ConnectionPool(conninfo=database_url, min_size=min_size, max_size=max_size, open=True)
