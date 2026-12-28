"""Utilitário compartilhado pelos dois streams SSE do processo (`/events` em
`routes.py`, `/chat` em `chat.py`): espera o próximo item de uma fila OU o sinal de
shutdown do servidor (H2b, #35), o que vier primeiro, com um teto de tempo.

Sem isso, cada gerador só olhava `request.is_disconnected()` (o cliente caiu?) e
nunca o desligamento do PRÓPRIO servidor — `asyncio.wait_for(queue.get(), timeout=...)`
ficava bloqueado até o cliente cair, mesmo depois de um `SIGTERM`. Com o painel aberto,
isso fazia o uvicorn esperar para sempre por essa conexão ("Waiting for connections to
close"), exigindo `kill -9` entre ensaios de gravação.
"""

from __future__ import annotations

import asyncio


async def wait_for_item_or_shutdown[T](
    queue: asyncio.Queue[T], shutdown_event: asyncio.Event, timeout: float
) -> T | None:
    """Devolve o próximo item da fila, ou `None` se o tempo esgotar ou o shutdown for
    sinalizado primeiro — quem chama distingue os dois casos conferindo
    `shutdown_event.is_set()` em seguida. Um item já pronto na fila é sempre entregue,
    mesmo que o shutdown tenha sido sinalizado no mesmo instante: nenhum evento se perde
    por causa do desligamento, só o próximo laço decide parar."""
    get_task: asyncio.Task[T] = asyncio.ensure_future(queue.get())
    shutdown_task: asyncio.Task[bool] = asyncio.ensure_future(shutdown_event.wait())
    try:
        done, _ = await asyncio.wait(
            {get_task, shutdown_task}, timeout=timeout, return_when=asyncio.FIRST_COMPLETED
        )
        if get_task in done:
            return get_task.result()
        return None
    finally:
        for task in (get_task, shutdown_task):
            if not task.done():
                task.cancel()
