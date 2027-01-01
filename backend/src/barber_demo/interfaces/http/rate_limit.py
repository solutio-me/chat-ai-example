"""Rate limit por IP de `POST /chat` (SEC1, #55): defesa de custo antes de expor o
domínio público — `/chat` em `AGENT_MODE=real` gasta a chave Anthropic a cada turno.

`InMemoryRateLimiter` é janela fixa (por minuto e por dia), em processo único, sem
nenhuma dependência nova (Redis etc.): decisão do PM no #55 — o deploy é 1 réplica,
então um limitador em memória basta e é mais simples de testar. O teto RÍGIDO de
gasto continua sendo a chave Anthropic dedicada com limite configurado no console
(fora deste processo) — este limitador é só a primeira linha de defesa.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

_SECONDS_PER_MINUTE = 60
_SECONDS_PER_DAY = 86_400


@dataclass(frozen=True, slots=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int = 0


class RateLimiter(Protocol):
    def check(self, key: str) -> RateLimitDecision: ...


@dataclass(slots=True)
class _Bucket:
    minute_window_start: int
    minute_count: int
    day_window_start: int
    day_count: int


class InMemoryRateLimiter:
    """Um balde por chave (IP), com contagem de janela fixa por minuto e por dia.

    Janela fixa (não log deslizante) de propósito: memória O(1) por chave, simples
    de raciocinar e de testar com um relógio injetado — o tradeoff conhecido (um
    cliente pode enviar até `2x per_minute` perto da borda de dois minutos) é
    aceitável para a defesa de custo que este ticket pede, não uma garantia exata.

    `threading.Lock`, não `asyncio.Lock`: o uvicorn deste demo roda em processo/
    worker único (decisão do PM no #55) e a seção crítica é só aritmética — nunca
    bloqueia por E/S, então não há risco real de travar o event loop.

    Baldes de IPs que pararam de mandar requisições nunca seriam liberados sozinhos
    (achado não bloqueante da revisão do #55): `check()` varre e descarta os baldes
    do dia anterior uma vez por dia (na primeira chamada depois da virada), então a
    memória não cresce para sempre com o acúmulo de IPs distintos ao longo do tempo.
    """

    def __init__(
        self,
        *,
        per_minute: int,
        per_day: int,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._per_minute = per_minute
        self._per_day = per_day
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets: dict[str, _Bucket] = {}
        self._last_pruned_day_start: int | None = None

    def check(self, key: str) -> RateLimitDecision:
        now = self._clock()
        minute_start = int(now // _SECONDS_PER_MINUTE) * _SECONDS_PER_MINUTE
        day_start = int(now // _SECONDS_PER_DAY) * _SECONDS_PER_DAY

        with self._lock:
            if self._last_pruned_day_start != day_start:
                self._prune_stale_buckets(day_start)
                self._last_pruned_day_start = day_start

            bucket = self._buckets.get(key)
            if bucket is None or bucket.day_window_start != day_start:
                bucket = _Bucket(minute_start, 0, day_start, 0)
            elif bucket.minute_window_start != minute_start:
                bucket.minute_window_start = minute_start
                bucket.minute_count = 0

            if bucket.minute_count >= self._per_minute:
                self._buckets[key] = bucket
                retry_after = bucket.minute_window_start + _SECONDS_PER_MINUTE - now
                return RateLimitDecision(
                    allowed=False, retry_after_seconds=_ceil_seconds(retry_after)
                )
            if bucket.day_count >= self._per_day:
                self._buckets[key] = bucket
                retry_after = bucket.day_window_start + _SECONDS_PER_DAY - now
                return RateLimitDecision(
                    allowed=False, retry_after_seconds=_ceil_seconds(retry_after)
                )

            bucket.minute_count += 1
            bucket.day_count += 1
            self._buckets[key] = bucket
            return RateLimitDecision(allowed=True)

    def _prune_stale_buckets(self, day_start: int) -> None:
        """Descarta os baldes que não foram tocados hoje (ainda no dia anterior):
        chamado sob `self._lock`, uma vez por dia (achado não bloqueante do #55)."""
        stale_keys = [
            key for key, bucket in self._buckets.items() if bucket.day_window_start != day_start
        ]
        for key in stale_keys:
            del self._buckets[key]


def _ceil_seconds(seconds: float) -> int:
    return max(int(seconds) + 1, 1)
