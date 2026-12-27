"""Fábrica `create_app`: monta a API FastAPI do painel da equipe (H1) — rotas, barramento
de eventos, CORS de desenvolvimento, tratadores de erro e o frontend estático.

Tudo entra por parâmetro (repositórios, catálogo, relógio, barramento, settings), com
defaults em memória: trocar por Postgres de verdade (B3) é passar outro argumento, sem
mudar nenhuma rota. `/chat` (H2) é fora de escopo deste módulo.

Os defaults em memória são os adaptadores CANÔNICOS de B1/B2 (`infrastructure.scheduling`,
`infrastructure.handoff_repository`), não uma cópia própria do H1: nasceu uma antes
(revisão do #22), mas usava um catálogo de serviços com IDs próprios, divergentes do
`BARBER_HOUSE_SERVICES` que B1/B3 já compartilham — exatamente o bug que a revisão do
B3 (#17) pegou e corrigiu lá. Reaproveitar evita reintroduzi-lo aqui.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from barber_demo.application.ports import (
    AppointmentRepository,
    Clock,
    HandoffRepository,
    ServiceCatalog,
)
from barber_demo.infrastructure.config import Settings
from barber_demo.infrastructure.events.in_process_bus import InProcessEventBus
from barber_demo.infrastructure.handoff_repository import InMemoryHandoffRepository
from barber_demo.infrastructure.scheduling.in_memory_appointment_repository import (
    InMemoryAppointmentRepository,
)
from barber_demo.infrastructure.scheduling.in_memory_service_catalog import (
    InMemoryServiceCatalog,
)
from barber_demo.interfaces.http.default_clock import SettingsClock
from barber_demo.interfaces.http.errors import register_error_handlers
from barber_demo.interfaces.http.routes import build_panel_router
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
    frontend_build_dir: Path | None = None,
    db_ping: Callable[[], bool] | None = None,
) -> FastAPI:
    """Cria a aplicação FastAPI. Toda dependência tem um default seguro para subir a
    API sozinha (sem Postgres, sem agente, sem frontend) — exatamente o que os testes
    com `TestClient` e o critério de aceite "servidor sobe mesmo sem build" exigem.

    `db_ping`: opcional, testa a conexão de verdade para `GET /health.db` (revisão do
    #22). Sem ele, `db` reflete só se `DATABASE_URL` foi configurada, não se o Postgres
    responde — quem compuser a app com um `ConnectionPool` de verdade (D2/G4) deve
    passar algo como `lambda: pool.check() is None`.
    """
    resolved_settings = settings if settings is not None else Settings.from_env()
    resolved_appointment_repo = appointment_repo or InMemoryAppointmentRepository()
    resolved_handoff_repo = handoff_repo or InMemoryHandoffRepository()
    resolved_service_catalog = service_catalog or InMemoryServiceCatalog()
    resolved_event_bus = event_bus or InProcessEventBus()
    resolved_clock = clock or SettingsClock(resolved_settings)
    resolved_frontend_dir = frontend_build_dir or _DEFAULT_FRONTEND_BUILD_DIR

    app = FastAPI(title="Barber House Demo — Painel", version="0.1.0")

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
        )
    )

    # Catch-all de SPA: sempre por último, senão intercepta as rotas da API acima.
    mount_frontend(app, resolved_frontend_dir)

    return app
