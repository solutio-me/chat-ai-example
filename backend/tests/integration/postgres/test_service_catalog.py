"""Testes de integração de `PostgresServiceCatalog` contra um Postgres real."""

from __future__ import annotations

import pytest
from psycopg_pool import ConnectionPool

from barber_demo.infrastructure.postgres.service_catalog import PostgresServiceCatalog

pytestmark = pytest.mark.integration


def test_get_returns_seeded_service(db_pool: ConnectionPool) -> None:
    catalog = PostgresServiceCatalog(db_pool)
    service = catalog.get("haircut")
    assert service is not None
    assert service.name == "Haircut"
    assert service.price_cents == 2500


def test_get_unknown_service_returns_none(db_pool: ConnectionPool) -> None:
    catalog = PostgresServiceCatalog(db_pool)
    assert catalog.get("does-not-exist") is None


def test_list_all_includes_seeded_service(db_pool: ConnectionPool) -> None:
    catalog = PostgresServiceCatalog(db_pool)
    ids = [service.id for service in catalog.list_all()]
    assert "haircut" in ids
