"""Testes unitários do adaptador `AnthropicLlmClient` (G2, #21) com cliente simulado:
nenhum teste aqui faz chamada de rede. O teste com a API real está em
`test_client_live.py`, marcado `live` e pulado sem `ANTHROPIC_API_KEY`/`ANTHROPIC_MODEL`.
"""

from __future__ import annotations

from typing import Any

import anthropic
import httpx2
import pytest

from barber_demo.application.llm import (
    LlmAuthenticationError,
    LlmConfigurationError,
    LlmMessage,
    LlmRateLimitedError,
    LlmServiceUnavailableError,
    LlmTimeoutError,
    ToolCall,
    ToolSchema,
)
from barber_demo.infrastructure.anthropic.client import AnthropicLlmClient

_FAKE_API_KEY = "sk-ant-should-never-appear-anywhere"


class _FakeBlock:
    def __init__(self, type_: str, **kwargs: Any) -> None:
        self.type = type_
        for key, value in kwargs.items():
            setattr(self, key, value)


class _FakeUsage:
    def __init__(
        self,
        *,
        input_tokens: int = 10,
        output_tokens: int = 5,
        cache_creation_input_tokens: int = 0,
        cache_read_input_tokens: int = 0,
    ) -> None:
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.cache_creation_input_tokens = cache_creation_input_tokens
        self.cache_read_input_tokens = cache_read_input_tokens


class _FakeMessage:
    def __init__(self, content: list[_FakeBlock], usage: _FakeUsage | None = None) -> None:
        self.content = content
        self.usage = usage or _FakeUsage()


class _FakeStream:
    """Simula o context manager que `client.messages.stream(...)` devolve."""

    def __init__(
        self, final_message: _FakeMessage | None = None, error: Exception | None = None
    ) -> None:
        self._final_message = final_message
        self._error = error

    def __enter__(self) -> _FakeStream:
        if self._error is not None:
            raise self._error
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def get_final_message(self) -> _FakeMessage:
        assert self._final_message is not None
        return self._final_message


class _FakeMessagesResource:
    def __init__(self, stream_result: _FakeStream) -> None:
        self._stream_result = stream_result
        self.last_request: dict[str, Any] | None = None

    def stream(self, **kwargs: Any) -> _FakeStream:
        self.last_request = kwargs
        return self._stream_result


class _FakeAnthropicClient:
    def __init__(self, stream_result: _FakeStream) -> None:
        self.messages = _FakeMessagesResource(stream_result)


def _client_for(stream_result: _FakeStream) -> tuple[AnthropicLlmClient, _FakeMessagesResource]:
    fake = _FakeAnthropicClient(stream_result)
    adapter = AnthropicLlmClient(api_key=_FAKE_API_KEY, model="claude-test", client=fake)  # type: ignore[arg-type]
    return adapter, fake.messages


def _api_status_error(
    exc_type: type[anthropic.APIStatusError], status: int
) -> anthropic.APIStatusError:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx2.Response(
        status,
        request=request,
        json={"type": "error", "error": {"type": "x", "message": "erro simulado"}},
    )
    return exc_type("erro simulado", response=response, body=None)


_SOME_TOOLS = (ToolSchema(name="get_free_slots", description="...", parameters={"type": "object"}),)
_SOME_MESSAGES = (LlmMessage(role="user", content="oi"),)


def test_configuration_error_when_model_is_empty() -> None:
    with pytest.raises(LlmConfigurationError):
        AnthropicLlmClient(api_key=_FAKE_API_KEY, model="")


def test_success_returns_text_and_logs_cache_usage(caplog: pytest.LogCaptureFixture) -> None:
    message = _FakeMessage(
        content=[_FakeBlock("text", text="Olá! Como posso ajudar?")],
        usage=_FakeUsage(cache_creation_input_tokens=120, cache_read_input_tokens=0),
    )
    adapter, _ = _client_for(_FakeStream(final_message=message))

    with caplog.at_level("INFO"):
        response = adapter.complete(_SOME_MESSAGES, _SOME_TOOLS, system="prefixo estável")

    assert response.text == "Olá! Como posso ajudar?"
    assert response.tool_calls == ()
    assert any(record.message == "llm.usage" for record in caplog.records)


def test_success_with_tool_call_returns_structured_call() -> None:
    message = _FakeMessage(
        content=[
            _FakeBlock(
                "tool_use",
                id="toolu_1",
                name="get_free_slots",
                input={"date": "2026-06-19"},
            )
        ]
    )
    adapter, _ = _client_for(_FakeStream(final_message=message))

    response = adapter.complete(_SOME_MESSAGES, _SOME_TOOLS)

    assert response.text == ""
    assert response.tool_calls == (
        ToolCall(id="toolu_1", name="get_free_slots", arguments={"date": "2026-06-19"}),
    )


def test_request_marks_stable_system_prefix_with_cache_control() -> None:
    adapter, messages_resource = _client_for(_FakeStream(final_message=_FakeMessage(content=[])))

    adapter.complete(_SOME_MESSAGES, _SOME_TOOLS, system="você é o atendente da Barber House")

    request = messages_resource.last_request
    assert request is not None
    assert "temperature" not in request
    assert "effort" not in request
    assert "output_config" not in request
    assert request["system"] == [
        {
            "type": "text",
            "text": "você é o atendente da Barber House",
            "cache_control": {"type": "ephemeral"},
        }
    ]
    assert request["tools"] == [
        {"name": "get_free_slots", "description": "...", "input_schema": {"type": "object"}}
    ]


def test_request_omits_system_block_when_prefix_is_empty() -> None:
    adapter, messages_resource = _client_for(_FakeStream(final_message=_FakeMessage(content=[])))

    adapter.complete(_SOME_MESSAGES, ())

    request = messages_resource.last_request
    assert request is not None
    assert "system" not in request
    assert "tools" not in request


def test_groups_consecutive_tool_results_into_a_single_user_message() -> None:
    adapter, messages_resource = _client_for(_FakeStream(final_message=_FakeMessage(content=[])))

    history = (
        LlmMessage(role="user", content="marca um corte amanhã"),
        LlmMessage(
            role="assistant",
            content="",
            tool_calls=(
                ToolCall(id="toolu_1", name="get_free_slots", arguments={}),
                ToolCall(id="toolu_2", name="get_free_slots", arguments={"page": 2}),
            ),
        ),
        LlmMessage(role="tool", content='{"slots": []}', tool_call_id="toolu_1"),
        LlmMessage(role="tool", content='{"slots": []}', tool_call_id="toolu_2"),
    )

    adapter.complete(history, ())

    assert messages_resource.last_request is not None
    sent = messages_resource.last_request["messages"]
    assert sent[-1] == {
        "role": "user",
        "content": [
            {"type": "tool_result", "tool_use_id": "toolu_1", "content": '{"slots": []}'},
            {"type": "tool_result", "tool_use_id": "toolu_2", "content": '{"slots": []}'},
        ],
    }


def test_invalid_api_key_raises_llm_authentication_error_without_leaking_key() -> None:
    error = _api_status_error(anthropic.AuthenticationError, 401)
    adapter, _ = _client_for(_FakeStream(error=error))

    with pytest.raises(LlmAuthenticationError) as exc_info:
        adapter.complete(_SOME_MESSAGES, ())

    assert _FAKE_API_KEY not in str(exc_info.value)


def test_rate_limited_raises_llm_rate_limited_error() -> None:
    adapter, _ = _client_for(_FakeStream(error=_api_status_error(anthropic.RateLimitError, 429)))

    with pytest.raises(LlmRateLimitedError):
        adapter.complete(_SOME_MESSAGES, ())


def test_server_error_raises_llm_service_unavailable_error() -> None:
    error = _api_status_error(anthropic.InternalServerError, 500)
    adapter, _ = _client_for(_FakeStream(error=error))

    with pytest.raises(LlmServiceUnavailableError):
        adapter.complete(_SOME_MESSAGES, ())


def test_overloaded_also_raises_llm_service_unavailable_error() -> None:
    adapter, _ = _client_for(_FakeStream(error=_api_status_error(anthropic.OverloadedError, 529)))

    with pytest.raises(LlmServiceUnavailableError):
        adapter.complete(_SOME_MESSAGES, ())


def test_timeout_raises_llm_timeout_error() -> None:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    adapter, _ = _client_for(_FakeStream(error=anthropic.APITimeoutError(request=request)))

    with pytest.raises(LlmTimeoutError):
        adapter.complete(_SOME_MESSAGES, ())


def test_connection_error_raises_llm_service_unavailable_error() -> None:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    error = anthropic.APIConnectionError(message="conexão recusada", request=request)
    adapter, _ = _client_for(_FakeStream(error=error))

    with pytest.raises(LlmServiceUnavailableError):
        adapter.complete(_SOME_MESSAGES, ())
