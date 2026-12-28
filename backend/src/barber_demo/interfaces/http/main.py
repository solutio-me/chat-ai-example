"""Ponto de entrada do processo HTTP: `uvicorn barber_demo.interfaces.http.main:app`.

`AGENT_MODE=scripted` (default): composição mínima com os adaptadores em memória do H1,
sem Postgres nem chave.

`AGENT_MODE=real` (ticket H3, #34): monta a composição do agente real
(`interfaces.composition.build_composition`, G4) e passa seus repositórios Postgres,
catálogo de serviços, relógio e `agent_service` (embrulhado por `build_http_agent_service`
para aplicar o passo de identidade do CLI antes de cada turno) a `create_app` — o MESMO
Postgres que `/chat` usa é o que o painel (`/appointments`, `/handoffs`, `/events`) lê.
Falha de configuração (sem chave, banco fora) sai com mensagem clara e `exit 1`, nunca um
stack trace de `psycopg`/`anthropic` (mesmo critério do G4b para a CLI, `make flow`).
"""

from __future__ import annotations

import sys
from collections.abc import Callable

import psycopg
from fastapi import FastAPI

from barber_demo.infrastructure.config import Settings
from barber_demo.interfaces.composition import (
    CompositionError,
    build_composition,
    build_http_agent_service,
)
from barber_demo.interfaces.http.app import create_app


def _build_db_ping(database_url: str | None) -> Callable[[], bool] | None:
    if database_url is None:
        return None
    return lambda: _ping_database(database_url)


def _ping_database(database_url: str) -> bool:
    """Testa a conexão de verdade para `GET /health.db` (revisão do #22, item 4;
    decisão do PM: testar de verdade em vez de um terceiro valor fora do contrato §9,
    que só permite "ok"/"down"). Conexão nova e curta, não um pool: mesmo em
    `AGENT_MODE=real`, que já tem seu próprio pool (H3, #34), não vale a complexidade
    de compartilhá-lo aqui só para checar vivacidade (não serve tráfego).
    """
    try:
        with psycopg.connect(database_url, connect_timeout=2):
            return True
    except psycopg.Error:
        return False


def _build_app(settings: Settings) -> FastAPI:
    db_ping = _build_db_ping(settings.database_url)
    if settings.agent_mode != "real":
        return create_app(settings=settings, db_ping=db_ping)

    try:
        composition = build_composition(settings)
    except CompositionError as exc:
        # Nunca stack trace para um erro de configuração — mensagem e sai (mesmo
        # critério do G4b, #31, para a CLI `make flow`).
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from None

    return create_app(
        settings=settings,
        appointment_repo=composition.appointment_repo,
        handoff_repo=composition.handoff_repo,
        service_catalog=composition.service_catalog,
        clock=composition.clock,
        agent_service=build_http_agent_service(composition),
        db_ping=db_ping,
        on_shutdown=composition.close,
    )


_settings = Settings.from_env()
app = _build_app(_settings)
