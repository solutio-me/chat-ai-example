"""Trava de `tests/integration/postgres/conftest.py` (ticket T1, #33): sem
`TEST_DATABASE_URL`, nenhuma conexão real é aberta. `integration.postgres.conftest` é
importável aqui porque `tests/integration/` e `tests/integration/postgres/` têm
`__init__.py` (pacote de topo, ver `pythonpath` em pyproject.toml) — o mesmo truque que
`tests/contract/` já usava antes deste ticket.
"""

from __future__ import annotations

import psycopg
import pytest

from integration.postgres.conftest import (
    TEST_DATABASE_URL_ENV_VAR,
    _database_url,
    db_pool,
)


def test_skips_without_test_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sem a variável, pula — nunca cai num default que aponte para um banco de
    verdade (era `_DEFAULT_DATABASE_URL`, removido: esse default foi exatamente o
    que o QA do #27 truncou por acidente, por rodar `pytest` sem `DATABASE_URL`)."""
    monkeypatch.delenv(TEST_DATABASE_URL_ENV_VAR, raising=False)

    with pytest.raises(pytest.skip.Exception, match=TEST_DATABASE_URL_ENV_VAR):
        _database_url()


def test_refuses_the_shared_project_database_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mesmo com a variável definida, um nome de banco igual ao do projeto
    compartilhado (`barber_house`) é recusado — trava além da ausência da
    variável, para quem apontá-la para o banco errado por engano."""
    monkeypatch.setenv(
        TEST_DATABASE_URL_ENV_VAR, "postgresql://demo:x@127.0.0.1:5432/barber_house"
    )

    with pytest.raises(pytest.fail.Exception, match="barber_house"):
        _database_url()


def test_refuses_a_database_name_without_the_disposable_marker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Um nome que não é `barber_house` mas também não termina com o marcador de
    descartável (`_test`) é recusado do mesmo jeito — a lista de proibidos sozinha
    não bastaria contra um nome novo e desconhecido."""
    monkeypatch.setenv(TEST_DATABASE_URL_ENV_VAR, "postgresql://demo:x@127.0.0.1:5432/scratch")

    with pytest.raises(pytest.fail.Exception, match="descartável"):
        _database_url()


def test_accepts_a_database_name_with_the_disposable_marker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        TEST_DATABASE_URL_ENV_VAR, "postgresql://demo:x@127.0.0.1:15450/barber_house_test"
    )

    assert _database_url() == "postgresql://demo:x@127.0.0.1:15450/barber_house_test"


def test_accepts_a_query_string_after_the_disposable_database_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pedido da revisão (Revisor Python, nit não bloqueante): `?sslmode=...` depois
    do nome do banco não pode quebrar a extração via `urlsplit` — `path` nunca inclui
    a query string, então `barber_house_test?sslmode=require` ainda termina
    corretamente em `_test` aos olhos da guarda."""
    monkeypatch.setenv(
        TEST_DATABASE_URL_ENV_VAR,
        "postgresql://demo:x@127.0.0.1:15450/barber_house_test?sslmode=require",
    )

    assert (
        _database_url()
        == "postgresql://demo:x@127.0.0.1:15450/barber_house_test?sslmode=require"
    )


def test_db_pool_fixture_never_opens_a_connection_without_test_database_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Critério de aceite do ticket T1: sem `TEST_DATABASE_URL`, nenhuma conexão é
    aberta. Chama a função da fixture direto (não via pytest, que já trataria o skip
    sozinho) para provar que `psycopg.connect` nunca roda neste caminho."""
    monkeypatch.delenv(TEST_DATABASE_URL_ENV_VAR, raising=False)

    def _fail_if_called(*args: object, **kwargs: object) -> psycopg.Connection:
        raise AssertionError("psycopg.connect não devia ter sido chamado")

    monkeypatch.setattr(psycopg, "connect", _fail_if_called)

    raw_db_pool = getattr(db_pool, "__wrapped__")  # noqa: B009 - acesso à função não decorada
    with pytest.raises(pytest.skip.Exception, match=TEST_DATABASE_URL_ENV_VAR):
        next(raw_db_pool())
