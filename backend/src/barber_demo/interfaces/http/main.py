"""Ponto de entrada do processo HTTP: `uvicorn barber_demo.interfaces.http.main:app`.

Composição mínima lendo `Settings` do ambiente, com os adaptadores em memória do H1.
Trocar por Postgres de verdade (B3) é uma composição futura (ex.: D2) — passa outros
argumentos a `create_app`, sem mudar nenhuma rota.
"""

from __future__ import annotations

from collections.abc import Callable

import psycopg

from barber_demo.infrastructure.config import Settings
from barber_demo.interfaces.http.app import create_app


def _build_db_ping(database_url: str | None) -> Callable[[], bool] | None:
    if database_url is None:
        return None
    return lambda: _ping_database(database_url)


def _ping_database(database_url: str) -> bool:
    """Testa a conexão de verdade para `GET /health.db` (revisão do #22, item 4;
    decisão do PM: testar de verdade em vez de um terceiro valor fora do contrato §9,
    que só permite "ok"/"down"). Conexão nova e curta, não um pool: para só checar
    vivacidade (não servir tráfego), não vale a complexidade de compartilhar aqui o
    pool que a composição real com Postgres (D2/G4) vai trazer depois.
    """
    try:
        with psycopg.connect(database_url, connect_timeout=2):
            return True
    except psycopg.Error:
        return False


_settings = Settings.from_env()
app = create_app(settings=_settings, db_ping=_build_db_ping(_settings.database_url))
