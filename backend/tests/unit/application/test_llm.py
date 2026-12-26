from barber_demo.application.llm import (
    LlmMessage,
    LlmResponse,
    ToolCall,
    ToolResult,
    ToolSchema,
)


def test_llm_message_defaults_to_no_tool_calls() -> None:
    message = LlmMessage(role="user", content="Hi!")
    assert message.tool_calls == ()
    assert message.tool_call_id is None


def test_llm_response_can_carry_tool_calls() -> None:
    call = ToolCall(id="call-1", name="get_free_slots", arguments={"date": "2026-12-27"})
    response = LlmResponse(text="", tool_calls=(call,))
    assert response.tool_calls[0].name == "get_free_slots"


def test_tool_schema_parameters_default_to_empty_mapping() -> None:
    schema = ToolSchema(name="get_free_slots", description="Lista horários livres.")
    assert schema.parameters == {}


def test_tool_result_defaults_to_empty_data_and_no_error() -> None:
    result = ToolResult(ok=True)
    assert result.data == {}
    assert result.error is None
