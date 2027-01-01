"""`POST /chat`: conversa com o agente, em SSE (`docs/api-contract.md` §1).

Liga uma dependência no formato de `AgentService` (real, G1, ou `ScriptedAgent` — ver
`scripted_agent.py`) ao protocolo SSE do contrato. `respond()` é um gerador SÍNCRONO
(pode bloquear: a chamada real ao Claude via G2 é uma chamada de rede síncrona) — por
isso roda numa thread dedicada, nunca direto no event loop. Os eventos chegam ao lado
assíncrono por uma `asyncio.Queue`, alimentada via `loop.call_soon_threadsafe` (uma
`asyncio.Queue` não é seguro usar de outra thread sem isso).

Publica no barramento do painel (`EventPublisher`) todo `AppointmentEvent`/
`HandoffEvent` que a sessão emite, nos dois modos — nenhum caso de uso de agendamento
(B1) publica sozinho (só `HandOffToHuman`, B2, publica por si; o `ScriptedAgent` injeta
um publisher nulo nele de propósito, para não duplicar — ver a docstring de
`scripted_agent.py`, seção "Decisão de publicação").

Desconexão do cliente (revisão do #7, item não bloqueante 4): "cancelar" aqui significa
só parar de repassar eventos ao cliente que já caiu, nunca interromper um efeito colateral
em andamento (reserva, handoff) nem a chamada ao agente em curso. A thread do agente só
nota `stop_event` DEPOIS que o `yield` atual retorna — se esse `yield` veio depois de
`book_appointment`/`handoff_to_human` já terem rodado, a reserva/transferência já está
commitada e fica valendo, mesmo sem ninguém para receber a resposta. Isso é intencional
(um agendamento feito não devia sumir só porque a aba fechou), não um bug.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import threading
from collections.abc import AsyncIterator, Generator, Iterator
from typing import Protocol, cast, runtime_checkable

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from barber_demo.application.events import (
    AgentEvent,
    AppointmentEvent,
    DoneEvent,
    ErrorEvent,
    HandoffEvent,
    TokenEvent,
    ToolEvent,
    TypingEvent,
)
from barber_demo.application.ports import EventPublisher
from barber_demo.interfaces.http.client_ip import resolve_client_ip
from barber_demo.interfaces.http.errors import ApiError
from barber_demo.interfaces.http.rate_limit import RateLimiter
from barber_demo.interfaces.http.sse import wait_for_item_or_shutdown

logger = logging.getLogger("barber_demo.http")

_MAX_MESSAGE_LENGTH = 2000
_SESSION_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"
_POLL_INTERVAL_SECONDS = 0.5
"""Intervalo de checagem de `request.is_disconnected()` enquanto não chega evento novo.
Nunca aparece no stream (`/chat`, ao contrário de `/events`, não tem heartbeat no
contrato) — é só o quão rápido uma desconexão do cliente é percebida pelo servidor."""

_GENERIC_ERROR_MESSAGE = "Something went wrong. Please try again."


@runtime_checkable
class AgentServiceLike(Protocol):
    """Forma mínima que `/chat` precisa. `application.agent.service.AgentService` (G1)
    e `ScriptedAgent` (deste ticket) satisfazem por duck typing — não existe (de
    propósito) um `Protocol` formal em `application.ports` para isso, porque G1 é um
    dataclass concreto, não uma interface, e mudar isso é fora do escopo do H2."""

    def respond(self, session_id: str, message: str) -> Iterator[AgentEvent]: ...


class ChatRequest(BaseModel):
    """Corpo de `POST /chat` (`docs/api-contract.md` §1.2).

    O limite de 2000 caracteres e a regra de "não vazio após strip()" são conferidos à
    mão na rota, não aqui: a diferença entre os dois é o STATUS HTTP (422 vs 413), que
    uma única `Field` de Pydantic não expressa.
    """

    session_id: str = Field(pattern=_SESSION_ID_PATTERN)
    message: str


_DONE = object()
"""Sentinela na fila: o gerador do agente terminou (nenhum `AgentEvent` a mais)."""


def build_chat_router(
    *,
    agent_service: AgentServiceLike,
    event_bus: EventPublisher,
    shutdown_event: asyncio.Event,
    rate_limiter: RateLimiter,
    trusted_proxy_hops: int = 0,
) -> APIRouter:
    """Monta o router de `/chat`, fechado sobre as dependências já resolvidas por
    `create_app` (mesmo padrão de `routes.build_panel_router`, H1: sem framework de DI).

    `rate_limiter`/`trusted_proxy_hops` (SEC1, #55): `/chat` é público e gasta a
    chave Anthropic em `AGENT_MODE=real`, então todo turno é contado por IP ANTES de
    abrir o stream — estourar o limite vira `429` comum (§1.2 do contrato: erro de
    validação/limite acontece antes do stream, nunca um evento `error` no meio dele)."""
    router = APIRouter()

    @router.post("/chat")
    async def post_chat(request: Request, payload: ChatRequest) -> StreamingResponse:
        message = _validated_message(payload.message)
        _enforce_rate_limit(request, rate_limiter, trusted_proxy_hops)
        return StreamingResponse(
            _chat_stream(
                request, agent_service, event_bus, payload.session_id, message, shutdown_event
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    return router


def _validated_message(raw: str) -> str:
    """`message` não vazia (1-2000 chars após `strip()`, §1.2 do contrato). Erros de
    validação acontecem ANTES do stream abrir, então usam o status HTTP (422/413), não
    um evento `error` — por isso `ApiError`, não uma exceção dentro do gerador SSE."""
    stripped = raw.strip()
    if not stripped:
        raise ApiError(
            422,
            "invalid_request",
            "Field 'message' must be a non-empty string of at most 2000 characters.",
        )
    if len(stripped) > _MAX_MESSAGE_LENGTH:
        raise ApiError(
            413,
            "message_too_long",
            "Your message is too long. Please keep it under 2000 characters.",
        )
    return stripped


def _enforce_rate_limit(
    request: Request, rate_limiter: RateLimiter, trusted_proxy_hops: int
) -> None:
    """Teto por IP/minuto e por IP/dia (SEC1, #55). `429` com `Retry-After`, nunca um
    evento `error` — o turno ainda nem começou a custar tokens do agente."""
    client_ip = resolve_client_ip(request, trusted_proxy_hops)
    decision = rate_limiter.check(client_ip)
    if not decision.allowed:
        raise ApiError(
            429,
            "too_many_requests",
            "Too many messages in a short time. Please wait a moment and try again.",
            headers={"Retry-After": str(decision.retry_after_seconds)},
        )


def _put_nowait_if_loop_alive(
    loop: asyncio.AbstractEventLoop, out_queue: asyncio.Queue[object], item: object
) -> None:
    """`call_soon_threadsafe` depois que o loop já fechou levanta `RuntimeError` — pode
    acontecer de verdade (não só em teste) se o processo terminar de desligar (H2b,
    #35) enquanto a chamada de rede real do agente (modo `real`) ainda está em curso:
    o stream SSE já retornou (ninguém mais lê `out_queue`), então descartar aqui é
    seguro; deixar a exceção escapar derrubaria a thread com um erro não tratado."""
    with contextlib.suppress(RuntimeError):
        loop.call_soon_threadsafe(out_queue.put_nowait, item)


def _drain_agent_in_thread(
    respond: Generator[AgentEvent, None, None],
    loop: asyncio.AbstractEventLoop,
    out_queue: asyncio.Queue[object],
    stop_event: threading.Event,
) -> None:
    """Roda na thread dedicada: consome o gerador síncrono do agente (pode bloquear —
    chamada de rede real no modo `real`) e repassa cada evento ao lado assíncrono via
    `call_soon_threadsafe` (`asyncio.Queue` não é thread-safe para operações entre
    threads sem essa ponte).

    Para no próximo evento depois que o cliente cai ou o servidor desliga (`stop_event`),
    fechando o gerador NESTA MESMA thread — só é seguro chamar `generator.close()` de
    dentro da thread que já está iterando sobre ele (é exatamente o caso aqui; de outra
    thread, enquanto ele roda, levantaria `ValueError: generator already executing`)."""
    try:
        for event in respond:
            _put_nowait_if_loop_alive(loop, out_queue, event)
            if stop_event.is_set():
                respond.close()
                return
    except Exception as exc:  # noqa: BLE001 - nunca derruba a thread nem perde o erro
        logger.error("chat.agent_thread_failed", exc_info=exc)
        _put_nowait_if_loop_alive(
            loop,
            out_queue,
            ErrorEvent(code="internal_error", message=_GENERIC_ERROR_MESSAGE),
        )
    _put_nowait_if_loop_alive(loop, out_queue, _DONE)


async def _chat_stream(
    request: Request,
    agent_service: AgentServiceLike,
    event_bus: EventPublisher,
    session_id: str,
    message: str,
    shutdown_event: asyncio.Event,
) -> AsyncIterator[str]:
    """Gera os frames SSE de um turno (`docs/api-contract.md` §1.4): `typing` →
    (`tool`)* → (`appointment`|`handoff`)* → (`token`)* → `done`, ou `error` terminal a
    qualquer momento. Cancela o trabalho (`stop_event`) se o cliente desconectar OU se
    o PRÓPRIO servidor estiver desligando (`shutdown_event`, H2b, #35) — em TODA saída
    do gerador (desconexão, shutdown, fim normal ou exceção), via `finally`. Sem o
    `shutdown_event`, um turno em andamento fazia o uvicorn esperar para sempre por
    esta conexão num `SIGTERM`, mesmo sem ninguém mais lendo o stream."""
    loop = asyncio.get_running_loop()
    out_queue: asyncio.Queue[object] = asyncio.Queue()
    stop_event = threading.Event()
    # `AgentServiceLike.respond` é tipado como `Iterator` (a forma mínima que a
    # interface exige); as duas implementações reais (`AgentService`, `ScriptedAgent`)
    # são funções geradoras de verdade, então `.close()` sempre existe em runtime —
    # `cast` só alinha o tipo estático com essa garantia.
    respond = cast(
        "Generator[AgentEvent, None, None]", agent_service.respond(session_id, message)
    )
    thread = threading.Thread(
        target=_drain_agent_in_thread,
        args=(respond, loop, out_queue, stop_event),
        daemon=True,
    )
    thread.start()
    try:
        while True:
            if shutdown_event.is_set():
                return
            if await request.is_disconnected():
                return
            item = await wait_for_item_or_shutdown(
                out_queue, shutdown_event, _POLL_INTERVAL_SECONDS
            )
            if item is None:
                continue
            if item is _DONE:
                return
            event = cast(AgentEvent, item)
            if isinstance(event, (AppointmentEvent, HandoffEvent)):
                event_bus.publish(session_id, event)
            yield _to_sse_frame(event)
            if isinstance(event, (DoneEvent, ErrorEvent)):
                return
    except Exception as exc:  # noqa: BLE001 - stream já aberto: só pode terminar com
        # `error`, nunca derrubar a conexão nem o servidor (§5 do contrato: "depois que
        # o 200 OK saiu, falhas viram um evento error terminal").
        logger.error(
            "chat.stream_failed",
            exc_info=exc,
            extra={"fields": {"session_id": session_id}},
        )
        yield _to_sse_frame(ErrorEvent(code="internal_error", message=_GENERIC_ERROR_MESSAGE))
    finally:
        stop_event.set()


def _to_sse_frame(event: AgentEvent) -> str:
    return f"event: {event.type}\ndata: {json.dumps(_event_payload(event))}\n\n"


def _event_payload(event: AgentEvent) -> dict[str, object]:
    if isinstance(event, TypingEvent):
        return {}
    if isinstance(event, TokenEvent):
        return {"text": event.text}
    if isinstance(event, ToolEvent):
        return {"name": event.name, "status": event.status}
    if isinstance(event, AppointmentEvent):
        return {"card": dict(event.card)}
    if isinstance(event, HandoffEvent):
        return {"card": dict(event.card)}
    if isinstance(event, DoneEvent):
        return {}
    if isinstance(event, ErrorEvent):
        return {"code": event.code, "message": event.message}
    raise AssertionError(f"Unhandled AgentEvent type: {event!r}")  # pragma: no cover
