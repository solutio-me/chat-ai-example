"""Testes do barramento de eventos em processo (H1): vários assinantes recebem o mesmo
evento; um assinante que nunca lê não trava `publish` nem os outros.
"""

from __future__ import annotations

import asyncio

import pytest

from barber_demo.application.events import DoneEvent, TypingEvent
from barber_demo.application.ports import EventPublisher
from barber_demo.infrastructure.events.in_process_bus import InProcessEventBus


def test_satisfies_event_publisher_port() -> None:
    assert isinstance(InProcessEventBus(), EventPublisher)


def test_publish_without_subscribers_does_not_raise() -> None:
    bus = InProcessEventBus()
    bus.publish("s1", TypingEvent())  # não deve levantar nem travar


@pytest.mark.asyncio
async def test_two_subscribers_receive_the_same_event() -> None:
    bus = InProcessEventBus()
    async with bus.subscribe() as queue_a, bus.subscribe() as queue_b:
        assert bus.subscriber_count() == 2
        bus.publish("s1", TypingEvent())

        received_a = await asyncio.wait_for(queue_a.get(), timeout=1)
        received_b = await asyncio.wait_for(queue_b.get(), timeout=1)

        assert received_a.session_id == "s1"
        assert received_b.session_id == "s1"
        assert received_a.event == TypingEvent()
        assert received_b.event == TypingEvent()
    assert bus.subscriber_count() == 0


@pytest.mark.asyncio
async def test_slow_subscriber_does_not_block_publish_or_other_subscribers() -> None:
    bus = InProcessEventBus()
    async with bus.subscribe() as slow_queue, bus.subscribe() as fast_queue:
        # "lento" aqui = nunca lê a própria fila. `publish` precisa devolver na hora
        # mesmo assim (put_nowait nunca bloqueia), e o outro assinante recebe normal.
        for _ in range(100):
            bus.publish("s1", TypingEvent())

        fast_received = await asyncio.wait_for(fast_queue.get(), timeout=1)
        assert fast_received.event == TypingEvent()
        assert slow_queue.qsize() == 100


@pytest.mark.asyncio
async def test_unsubscribe_on_exit_removes_the_queue_even_after_an_error() -> None:
    bus = InProcessEventBus()
    with pytest.raises(RuntimeError):
        async with bus.subscribe():
            assert bus.subscriber_count() == 1
            raise RuntimeError("cliente caiu no meio da leitura")
    assert bus.subscriber_count() == 0


@pytest.mark.asyncio
async def test_published_event_carries_the_session_id_and_the_event() -> None:
    bus = InProcessEventBus()
    async with bus.subscribe() as queue:
        bus.publish("demo-session", DoneEvent())
        published = await asyncio.wait_for(queue.get(), timeout=1)
        assert published.session_id == "demo-session"
        assert published.event == DoneEvent()
