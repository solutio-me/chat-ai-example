import pytest

from barber_demo.application.agent.conversation import InMemoryConversationStore
from barber_demo.application.llm import LlmMessage


def test_history_starts_empty_for_unknown_session() -> None:
    store = InMemoryConversationStore()
    assert store.history("unknown") == ()


def test_append_and_history_preserve_order() -> None:
    store = InMemoryConversationStore()
    store.append("s1", LlmMessage(role="user", content="Hi"))
    store.append("s1", LlmMessage(role="assistant", content="Hello!"))

    assert [m.content for m in store.history("s1")] == ["Hi", "Hello!"]


def test_sessions_are_isolated() -> None:
    store = InMemoryConversationStore()
    store.append("s1", LlmMessage(role="user", content="from s1"))
    store.append("s2", LlmMessage(role="user", content="from s2"))

    assert [m.content for m in store.history("s1")] == ["from s1"]
    assert [m.content for m in store.history("s2")] == ["from s2"]


def test_window_drops_oldest_messages_first() -> None:
    store = InMemoryConversationStore(window=2)
    for i in range(5):
        store.append("s1", LlmMessage(role="user", content=str(i)))

    assert [m.content for m in store.history("s1")] == ["3", "4"]


def test_window_must_be_at_least_one() -> None:
    with pytest.raises(ValueError):
        InMemoryConversationStore(window=0)
