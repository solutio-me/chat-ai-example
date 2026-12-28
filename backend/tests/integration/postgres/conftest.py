"""Fixtures dos testes `integration` deste pacote: tocam um Postgres real.

Pulam (`pytest.skip`) se o banco não estiver acessível — nunca falham por causa de
infraestrutura ausente, só por um bug real (critério de aceite deste ticket: "pulam se
o banco estiver fora").

`TEST_DATABASE_URL` (ticket T1, #33) é uma variável SEPARADA de `DATABASE_URL`, sem
valor padrão — o mesmo desenho do `EVAL_DATABASE_URL` do ticket E1 (#27):
`DATABASE_URL` é, por convenção, o Postgres compartilhado do projeto (`barber_house`),
e este pacote faz `TRUNCATE appointments, handoffs, kb_chunks` a CADA teste. Um
`pytest`/`make test` sem `DATABASE_URL` exportado usado de ter um default que caía
nesse mesmo banco compartilhado (porta 5432 do Compose local) — foi assim que o QA do
#27 truncou `barber_house` por acidente. Agora não há default nenhum: sem
`TEST_DATABASE_URL`, os testes de integração são pulados com aviso, nunca rodam contra
banco nenhum. Além disso, o nome do banco em `TEST_DATABASE_URL` precisa terminar com
o marcador `_DISPOSABLE_DB_SUFFIX` (abaixo) — nunca pode ser `barber_house` nem
qualquer outro nome sem esse marcador — mesmo que a variável esteja definida: uma
segunda trava, documentada em README.md/CLAUDE.md, para quem apontar a variável certa
para o banco errado por engano.

Limite conhecido (nit da revisão, Revisor Python, E1/T1 #33): a trava confere só o
NOME do banco na URL, nunca host nem porta — um nome terminado em `_test` em QUALQUER
servidor passa. A proteção real contra o Postgres compartilhado é o nome do banco, não
o endereço do servidor (que pode, de propósito, ser o mesmo servidor compartilhado,
com um banco diferente dentro — ver #32 D3, "banco por worktree").
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from urllib.parse import urlsplit

import psycopg
import pytest
from psycopg_pool import ConnectionPool

from barber_demo.infrastructure.postgres.migrations import migrate

TEST_DATABASE_URL_ENV_VAR = "TEST_DATABASE_URL"
_DISPOSABLE_DB_SUFFIX = "_test"
_FORBIDDEN_DB_NAMES = frozenset({"barber_house"})
_SEED_HAIRCUT_SQL = """
INSERT INTO services (id, name, price_cents, duration_minutes)
VALUES ('haircut', 'Haircut', 2500, 30)
ON CONFLICT (id) DO NOTHING
"""


def _database_name(database_url: str) -> str:
    return urlsplit(database_url).path.lstrip("/")


def _database_url() -> str:
    database_url = os.environ.get(TEST_DATABASE_URL_ENV_VAR)
    if not database_url:
        pytest.skip(
            f"{TEST_DATABASE_URL_ENV_VAR} não definida. Os testes de integração fazem "
            "TRUNCATE a cada teste — nunca aponte isto para o Postgres compartilhado "
            f"do projeto. Defina {TEST_DATABASE_URL_ENV_VAR} com a URL de um banco "
            f"isolado e descartável (nome terminado em {_DISPOSABLE_DB_SUFFIX!r}) antes "
            "de rodar os testes de integração."
        )

    db_name = _database_name(database_url)
    if db_name in _FORBIDDEN_DB_NAMES or not db_name.endswith(_DISPOSABLE_DB_SUFFIX):
        pytest.fail(
            f"{TEST_DATABASE_URL_ENV_VAR} aponta para o banco {db_name!r}, que não "
            f"parece descartável (precisa terminar em {_DISPOSABLE_DB_SUFFIX!r}, nunca "
            "ser 'barber_house') — recusado para nunca truncar o banco compartilhado "
            "do projeto por engano."
        )
    return database_url


@pytest.fixture
def db_pool() -> Iterator[ConnectionPool]:
    database_url = _database_url()
    try:
        with psycopg.connect(database_url, connect_timeout=2) as probe:
            migrate(probe)
    except psycopg.OperationalError:
        pytest.skip(f"Postgres indisponível em {database_url!r} — rode `make up` para testar")
        return

    pool = ConnectionPool(conninfo=database_url, min_size=1, max_size=4, open=True)
    with pool.connection() as conn, conn.cursor() as cur:
        # Isolamento entre testes: cada um parte de agenda/handoffs/kb_chunks vazios
        # (kb_chunks acrescentado pelo R3, para os testes de
        # `test_knowledge_repository.py` não verem trechos de outro teste), mas
        # mantém um serviço válido (FK de appointments.service_id).
        cur.execute("TRUNCATE appointments, handoffs, kb_chunks")
        cur.execute(_SEED_HAIRCUT_SQL)
    try:
        yield pool
    finally:
        pool.close()
