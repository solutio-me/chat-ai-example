"""Fábrica `create_app`: monta a API FastAPI do painel da equipe (H1) e do chat (H2) —
rotas, barramento de eventos, CORS de desenvolvimento, tratadores de erro e o frontend
estático.

Tudo entra por parâmetro (repositórios, catálogo, relógio, barramento, settings,
agente), com defaults em memória: trocar por Postgres de verdade (B3) ou pelo agente
real (G4) é passar outro argumento, sem mudar nenhuma rota.

Os defaults em memória são os adaptadores CANÔNICOS de B1/B2 (`infrastructure.scheduling`,
`infrastructure.handoff_repository`), não uma cópia própria do H1: nasceu uma antes
(revisão do #22), mas usava um catálogo de serviços com IDs próprios, divergentes do
`BARBER_HOUSE_SERVICES` que B1/B3 já compartilham — exatamente o bug que a revisão do
B3 (#17) pegou e corrigiu lá. Reaproveitar evita reintroduzi-lo aqui.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from barber_demo.application.ports import (
    AppointmentRepository,
    Clock,
    HandoffRepository,
    ServiceCatalog,
)
from barber_demo.domain.scheduling.business_calendar import BusinessCalendar
from barber_demo.infrastructure.config import Settings
from barber_demo.infrastructure.events.in_process_bus import InProcessEventBus
from barber_demo.infrastructure.handoff_repository import InMemoryHandoffRepository
from barber_demo.infrastructure.scheduling.in_memory_appointment_repository import (
    InMemoryAppointmentRepository,
)
from barber_demo.infrastructure.scheduling.in_memory_service_catalog import (
    InMemoryServiceCatalog,
)
from barber_demo.interfaces.http.chat import AgentServiceLike, build_chat_router
from barber_demo.interfaces.http.default_clock import SettingsClock
from barber_demo.interfaces.http.errors import register_error_handlers
from barber_demo.interfaces.http.rate_limit import InMemoryRateLimiter
from barber_demo.interfaces.http.routes import build_panel_router
from barber_demo.interfaces.http.scripted_agent import ScriptedAgent
from barber_demo.interfaces.http.static import mount_frontend

_DEFAULT_FRONTEND_BUILD_DIR = (
    Path(__file__).resolve().parents[5] / "frontend" / "build" / "web"
)


def create_app(
    *,
    settings: Settings | None = None,
    appointment_repo: AppointmentRepository | None = None,
    handoff_repo: HandoffRepository | None = None,
    service_catalog: ServiceCatalog | None = None,
    event_bus: InProcessEventBus | None = None,
    clock: Clock | None = None,
    agent_service: AgentServiceLike | None = None,
    frontend_build_dir: Path | None = None,
    db_ping: Callable[[], bool] | None = None,
    on_shutdown: Callable[[], None] | None = None,
) -> FastAPI:
    """Cria a aplicação FastAPI. Toda dependência tem um default seguro para subir a
    API sozinha (sem Postgres, sem agente, sem frontend) — exatamente o que os testes
    com `TestClient` e o critério de aceite "servidor sobe mesmo sem build" exigem.

    `db_ping`: opcional, testa a conexão de verdade para `GET /health.db` (revisão do
    #22). Sem ele, `db` reflete só se `DATABASE_URL` foi configurada, não se o Postgres
    responde — quem compuser a app com um `ConnectionPool` de verdade (D2/G4) deve
    passar algo como `lambda: pool.check() is None`.

    `agent_service` (H2, #7): o que liga `/chat` ao agente. Sem ele, `AGENT_MODE=scripted`
    sobe um `ScriptedAgent` (deste ticket) sobre as MESMAS instâncias de repositório/
    catálogo/relógio já resolvidas acima — o agendamento/handoff que ele cria aparece no
    painel como se fosse o agente real. `AGENT_MODE=real` só tem composição própria
    (`interfaces.composition.build_composition`, G4) fora daqui: `create_app` continua
    sem default para esse modo de propósito (falha cedo, não na primeira requisição a
    `/chat`) — é `main.py` (H3, #34) quem monta a composição e passa `agent_service`,
    `appointment_repo`, `handoff_repo`, `service_catalog` e `clock` já resolvidos daqui,
    para o painel e o `/chat` lerem e escreverem no MESMO Postgres.

    `on_shutdown` (H3, #34): fechado ao desligar o processo (`ConnectionPool.close()`
    da composição real, por exemplo) — `None` quando não há recurso para liberar (modo
    `scripted`, testes com `TestClient`).

    Shutdown gracioso dos streams SSE (H2b, #35): um `asyncio.Event` próprio (não o
    `on_shutdown` acima, que é sobre LIBERAR recursos, não sobre AVISAR os streams)
    é criado aqui, sinalizado junto com `on_shutdown` no desligamento ASGI, e passado
    a `/events` e `/chat` — sem isso, cada gerador só parava quando o CLIENTE caía,
    nunca quando o PRÓPRIO servidor pedia `SIGTERM`, e o uvicorn ficava preso em
    "Waiting for connections to close". Guardado em `app.state.shutdown_event` só
    para os testes poderem sinalizá-lo sem fechar o transporte (não é usado pelas
    rotas, que recebem o `asyncio.Event` direto por parâmetro).
    """
    resolved_settings = settings if settings is not None else Settings.from_env()
    resolved_appointment_repo = appointment_repo or InMemoryAppointmentRepository()
    resolved_handoff_repo = handoff_repo or InMemoryHandoffRepository()
    resolved_service_catalog = service_catalog or InMemoryServiceCatalog()
    resolved_event_bus = event_bus or InProcessEventBus()
    resolved_clock = clock or SettingsClock(resolved_settings)
    resolved_agent_service = agent_service or _default_agent_service(
        resolved_settings,
        appointment_repo=resolved_appointment_repo,
        handoff_repo=resolved_handoff_repo,
        service_catalog=resolved_service_catalog,
        clock=resolved_clock,
    )
    resolved_frontend_dir = frontend_build_dir or _DEFAULT_FRONTEND_BUILD_DIR

    shutdown_event = asyncio.Event()
    shutdown_handlers: list[Callable[[], object]] = [shutdown_event.set]
    if on_shutdown is not None:
        shutdown_handlers.append(on_shutdown)

    app = FastAPI(
        title="Barber House Demo — Painel",
        version="0.1.0",
        on_shutdown=shutdown_handlers,
    )
    app.state.shutdown_event = shutdown_event

    if resolved_settings.cors_allow_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(resolved_settings.cors_allow_origins),
            allow_credentials=False,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    register_error_handlers(app)

    app.include_router(
        build_panel_router(
            appointment_repo=resolved_appointment_repo,
            handoff_repo=resolved_handoff_repo,
            service_catalog=resolved_service_catalog,
            event_bus=resolved_event_bus,
            clock=resolved_clock,
            settings=resolved_settings,
            db_ping=db_ping,
            shutdown_event=shutdown_event,
        )
    )
    app.include_router(
        build_chat_router(
            agent_service=resolved_agent_service,
            event_bus=resolved_event_bus,
            shutdown_event=shutdown_event,
            rate_limiter=InMemoryRateLimiter(
                per_minute=resolved_settings.rate_limit_per_minute,
                per_day=resolved_settings.rate_limit_per_day,
            ),
            trusted_proxy_hops=resolved_settings.trusted_proxy_hops,
        )
    )

    # Catch-all de SPA: sempre por último, senão intercepta as rotas da API acima.
    mount_frontend(app, resolved_frontend_dir)

    return app


def _default_agent_service(
    settings: Settings,
    *,
    appointment_repo: AppointmentRepository,
    handoff_repo: HandoffRepository,
    service_catalog: ServiceCatalog,
    clock: Clock,
) -> AgentServiceLike:
    if settings.agent_mode == "scripted":
        calendar = BusinessCalendar(tz=ZoneInfo(settings.business_tz))
        return ScriptedAgent(
            appointment_repo=appointment_repo,
            handoff_repo=handoff_repo,
            service_catalog=service_catalog,
            clock=clock,
            calendar=calendar,
        )
    # AGENT_MODE=real: `create_app` continua sem compor o agente real sozinho, de
    # propósito (ver docstring da função) — quem faz isso é `main.py` (H3, #34), via
    # `interfaces.composition.build_composition`, passando `agent_service=` (e os
    # repositórios/catálogo/relógio Postgres) explicitamente. Chamar `create_app` em
    # AGENT_MODE=real sem passar `agent_service` (ex.: um teste ou script que esqueceu)
    # falha cedo e com mensagem clara, em vez de deixar `/chat` quebrar só na primeira
    # requisição.
    raise ValueError(
        "AGENT_MODE=real exige compor o AgentService real (reaproveitando "
        "interfaces.composition.build_composition, ticket G4) e passá-lo a "
        "create_app(agent_service=...); nenhum default existe para este modo. "
        "main.py já faz isso automaticamente — só acontece aqui se você chamar "
        "create_app() diretamente sem passar agent_service."
    )
