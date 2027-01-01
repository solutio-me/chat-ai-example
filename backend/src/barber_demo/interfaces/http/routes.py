"""Rotas HTTP do painel da equipe (`docs/api-contract.md` §6-9): `GET /appointments`,
`GET /handoffs`, `GET /events` (SSE) e `GET /health`. `/chat` (H2) não vive aqui.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from barber_demo.application.events import AppointmentEvent, HandoffEvent
from barber_demo.application.ports import (
    AppointmentRepository,
    Clock,
    HandoffRepository,
    ServiceCatalog,
)
from barber_demo.infrastructure.config import Settings
from barber_demo.infrastructure.events.in_process_bus import InProcessEventBus, PublishedEvent
from barber_demo.interfaces.http.dto import (
    AppointmentsResponse,
    HandoffsResponse,
    HealthResponse,
    appointment_to_card,
    handoff_to_card,
)
from barber_demo.interfaces.http.panel_auth import build_panel_auth_dependency
from barber_demo.interfaces.http.sse import wait_for_item_or_shutdown

logger = logging.getLogger("barber_demo.http")

_HEARTBEAT_SECONDS = 15.0


def build_panel_router(
    *,
    appointment_repo: AppointmentRepository,
    handoff_repo: HandoffRepository,
    service_catalog: ServiceCatalog,
    event_bus: InProcessEventBus,
    clock: Clock,
    settings: Settings,
    db_ping: Callable[[], bool] | None = None,
    shutdown_event: asyncio.Event,
) -> APIRouter:
    """Monta o router do painel, fechado sobre as dependências já resolvidas por
    `create_app` (sem framework de DI: o tamanho da demo não justifica).

    `require_panel_token` (SEC1, #55): guarda por token exigida em `/appointments`,
    `/handoffs` e `/events` — NUNCA em `/health` (orquestradores/Coolify precisam
    checar saúde sem credencial)."""
    router = APIRouter()
    require_panel_token = build_panel_auth_dependency(settings.panel_api_token)

    @router.get(
        "/appointments",
        response_model=AppointmentsResponse,
        dependencies=[Depends(require_panel_token)],
    )
    async def get_appointments() -> AppointmentsResponse:
        # Ordena aqui, não confia no adaptador: o port não garante ordem em list_all()
        # (nem o InMemoryAppointmentRepository de B1 nem o PostgresAppointmentRepository
        # de B3 prometem isso no Protocol), e o contrato exige start_at crescente (§6).
        appointments = sorted(appointment_repo.list_all(), key=lambda a: a.slot.start_at)
        return AppointmentsResponse(
            appointments=[appointment_to_card(a, service_catalog) for a in appointments]
        )

    @router.get(
        "/handoffs",
        response_model=HandoffsResponse,
        dependencies=[Depends(require_panel_token)],
    )
    async def get_handoffs() -> HandoffsResponse:
        # Mesmo raciocínio: o contrato exige created_at decrescente (§7), não garantido
        # pelo port nem pelo InMemoryHandoffRepository de B2.
        handoffs = sorted(handoff_repo.list_open(), key=lambda h: h.created_at, reverse=True)
        return HandoffsResponse(handoffs=[handoff_to_card(h) for h in handoffs])

    @router.get("/health", response_model=HealthResponse)
    async def get_health() -> HealthResponse:
        # `db_ping`, quando passado por quem compõe a app (ex.: D2/G4, dono de um
        # ConnectionPool de verdade), testa a conexão de fato. Sem ele, só sabemos que
        # `DATABASE_URL` foi configurada, não que o Postgres responde — o contrato §9
        # só permite "ok"/"down" (sem um terceiro estado tipo "configured"), então essa
        # aproximação é uma decisão registrada (revisão do #22), não um bug escondido.
        # `db_ping` é síncrono (ex.: `psycopg.connect` com timeout) — chamado direto
        # bloquearia o event loop por até o timeout do ping e atrasaria o SSE de
        # `/events`, que roda no mesmo loop (revisão do #22, rodada 3). `to_thread`
        # tira o ping do loop; sem `db_ping`, `_check_db_status` só lê um atributo e
        # não bloqueia nada, mas `to_thread` nesse caso é só uma troca de contexto.
        db_status = await asyncio.to_thread(_check_db_status, settings, db_ping)
        return HealthResponse(
            status="ok",
            mode=settings.agent_mode,
            db=db_status,
            time=clock.now(),
        )

    @router.get("/events", dependencies=[Depends(require_panel_token)])
    async def get_events(request: Request) -> StreamingResponse:
        return StreamingResponse(
            _event_stream(request, event_bus, shutdown_event),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    return router


def _check_db_status(settings: Settings, db_ping: Callable[[], bool] | None) -> str:
    if db_ping is not None:
        return "ok" if db_ping() else "down"
    return "ok" if settings.database_url else "down"


async def _event_stream(
    request: Request, event_bus: InProcessEventBus, shutdown_event: asyncio.Event
) -> AsyncIterator[str]:
    """Gera os frames SSE de um assinante: heartbeat a cada 15s de silêncio (§4/§8 do
    contrato), `appointment`/`handoff` ao vivo. Sai limpo se o cliente cair — o
    `finally` de `event_bus.subscribe()` remove o assinante; o servidor e os outros
    assinantes seguem intactos.

    Também sai limpo se o PRÓPRIO servidor estiver desligando (`shutdown_event`, H2b,
    #35): sem isso, só `request.is_disconnected()` encerrava o laço, e um painel
    aberto fazia o uvicorn esperar para sempre por esta conexão num `SIGTERM`.
    """
    async with event_bus.subscribe() as queue:
        while True:
            if shutdown_event.is_set():
                return
            if await request.is_disconnected():
                return
            published = await wait_for_item_or_shutdown(
                queue, shutdown_event, _HEARTBEAT_SECONDS
            )
            if published is None:
                if shutdown_event.is_set():
                    return
                yield ": heartbeat\n\n"
                continue
            frame = _to_sse_frame(published)
            if frame is not None:
                yield frame


def _to_sse_frame(published: PublishedEvent) -> str | None:
    """Só `appointment` e `handoff` aparecem no painel (§8); os demais tipos de
    `AgentEvent` (typing/token/tool/done/error) pertencem ao stream de `/chat`, H2.
    """
    event = published.event
    if isinstance(event, AppointmentEvent):
        return f"event: appointment\ndata: {json.dumps({'card': dict(event.card)})}\n\n"
    if isinstance(event, HandoffEvent):
        return f"event: handoff\ndata: {json.dumps({'card': dict(event.card)})}\n\n"
    return None
