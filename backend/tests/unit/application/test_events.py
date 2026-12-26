from barber_demo.application.events import (
    AppointmentEvent,
    DoneEvent,
    ErrorEvent,
    HandoffEvent,
    ToolEvent,
    TypingEvent,
)


def test_typing_event_discriminator() -> None:
    assert TypingEvent().type == "typing"


def test_tool_event_carries_name_and_status() -> None:
    event = ToolEvent(name="book_appointment", status="ok")
    assert event.type == "tool"
    assert event.name == "book_appointment"
    assert event.status == "ok"


def test_appointment_event_carries_card() -> None:
    event = AppointmentEvent(card={"customer_name": "Alex Demo"})
    assert event.type == "appointment"
    assert event.card["customer_name"] == "Alex Demo"


def test_handoff_event_carries_card() -> None:
    event = HandoffEvent(card={"reason": "refund"})
    assert event.type == "handoff"


def test_done_event_discriminator() -> None:
    assert DoneEvent().type == "done"


def test_error_event_carries_code_and_message() -> None:
    event = ErrorEvent(code="llm_timeout", message="O modelo não respondeu a tempo.")
    assert event.type == "error"
    assert event.code == "llm_timeout"
