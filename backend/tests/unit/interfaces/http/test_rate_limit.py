"""Testes de `InMemoryRateLimiter` (SEC1, #55): janela fixa por minuto/dia, em
processo único, com relógio injetado (sem `time.sleep`, determinístico).
"""

from __future__ import annotations

from barber_demo.interfaces.http.rate_limit import InMemoryRateLimiter


class _FakeClock:
    def __init__(self, start: float = 0.0) -> None:
        self._now = start

    def __call__(self) -> float:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now += seconds


def test_allows_requests_up_to_the_per_minute_limit() -> None:
    clock = _FakeClock()
    limiter = InMemoryRateLimiter(per_minute=3, per_day=100, clock=clock)

    for _ in range(3):
        assert limiter.check("1.2.3.4").allowed is True

    decision = limiter.check("1.2.3.4")
    assert decision.allowed is False
    assert decision.retry_after_seconds >= 1


def test_minute_window_resets_after_60_seconds() -> None:
    clock = _FakeClock()
    limiter = InMemoryRateLimiter(per_minute=2, per_day=100, clock=clock)

    assert limiter.check("1.2.3.4").allowed is True
    assert limiter.check("1.2.3.4").allowed is True
    assert limiter.check("1.2.3.4").allowed is False

    clock.advance(61)

    assert limiter.check("1.2.3.4").allowed is True


def test_day_limit_blocks_even_with_minute_budget_left() -> None:
    clock = _FakeClock()
    limiter = InMemoryRateLimiter(per_minute=100, per_day=2, clock=clock)

    assert limiter.check("1.2.3.4").allowed is True
    assert limiter.check("1.2.3.4").allowed is True

    decision = limiter.check("1.2.3.4")
    assert decision.allowed is False
    assert decision.retry_after_seconds >= 1


def test_day_window_resets_after_24_hours() -> None:
    clock = _FakeClock()
    limiter = InMemoryRateLimiter(per_minute=100, per_day=1, clock=clock)

    assert limiter.check("1.2.3.4").allowed is True
    assert limiter.check("1.2.3.4").allowed is False

    clock.advance(86_401)

    assert limiter.check("1.2.3.4").allowed is True


def test_stale_buckets_of_abandoned_ips_are_pruned_after_a_day_passes() -> None:
    # Achado não bloqueante da revisão do #55: sem isso, o dicionário de baldes
    # cresceria para sempre com IPs que pararam de mandar requisições.
    clock = _FakeClock()
    limiter = InMemoryRateLimiter(per_minute=100, per_day=100, clock=clock)

    limiter.check("1.1.1.1")  # nunca mais volta
    assert len(limiter._buckets) == 1

    clock.advance(86_401)
    limiter.check("2.2.2.2")  # outro IP, no dia seguinte

    assert "1.1.1.1" not in limiter._buckets
    assert "2.2.2.2" in limiter._buckets


def test_keys_are_independent() -> None:
    clock = _FakeClock()
    limiter = InMemoryRateLimiter(per_minute=1, per_day=100, clock=clock)

    assert limiter.check("1.1.1.1").allowed is True
    assert limiter.check("1.1.1.1").allowed is False
    # Outro IP nunca é afetado pelo consumo do primeiro.
    assert limiter.check("2.2.2.2").allowed is True
