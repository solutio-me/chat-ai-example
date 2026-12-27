"""Barramento de eventos em processo (assíncrono): implementa o port `EventPublisher`
para que `/events` (H1) — e no futuro `/chat`, H2 — publiquem no mesmo lugar.

Vários assinantes recebem a mesma sequência de eventos; um assinante lento (ou que nunca
lê) tem sua própria fila e nunca atrasa nem derruba a publicação para os outros.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from barber_demo.application.events import AgentEvent


@dataclass(frozen=True, slots=True)
class PublishedEvent:
    """Um `AgentEvent` com a sessão que o originou, como entregue pelo barramento."""

    session_id: str
    event: AgentEvent


class InProcessEventBus:
    """Implementação em memória do port `EventPublisher` (um processo, sem rede).

    `publish` nunca bloqueia num assinante: cada um tem sua própria `asyncio.Queue` sem
    limite de tamanho (o volume de eventos da demo é baixíssimo), então um assinante
    lento ou que nunca lê consome memória antes de atrasar os outros — nunca o
    contrário. Satisfaz `EventPublisher` (`application.ports`) via duck typing.
    """

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[PublishedEvent]] = set()
        self._lock = asyncio.Lock()

    def publish(self, session_id: str, event: AgentEvent) -> None:
        """Implementa `EventPublisher`. Síncrono de propósito (o port não é `async`):
        `put_nowait` nunca bloqueia porque as filas não têm limite de tamanho."""
        published = PublishedEvent(session_id=session_id, event=event)
        for queue in list(self._subscribers):
            queue.put_nowait(published)

    @asynccontextmanager
    async def subscribe(self) -> AsyncIterator[asyncio.Queue[PublishedEvent]]:
        """Assina o barramento: devolve uma fila só deste assinante.

        Usar como `async with bus.subscribe() as queue:` garante que o assinante é
        removido mesmo se o cliente cair ou a corrotina for cancelada (ex.: SSE que o
        cliente fechou) — "um assinante que cai não trava os outros nem derruba o
        servidor" é a fila sendo descartada aqui, nunca compartilhada entre conexões.
        """
        queue: asyncio.Queue[PublishedEvent] = asyncio.Queue()
        async with self._lock:
            self._subscribers.add(queue)
        try:
            yield queue
        finally:
            async with self._lock:
                self._subscribers.discard(queue)

    def subscriber_count(self) -> int:
        """Número de assinantes atuais (observabilidade e testes)."""
        return len(self._subscribers)
