"""Paridade de mapeamento entre `AnthropicLlmClient` (G2, #21) e `LangChainLlmClient`
(L2, #61): os dois implementam o MESMO port `LlmClient` (`application.llm`) e, para o
mesmo `LlmMessage`/`ToolSchema` de entrada e o mesmo erro de SDK, devem produzir o
MESMO `LlmResponse` ou a MESMA subclasse de `LlmError` — nenhum teste aqui faz chamada
de rede (cada adaptador recebe um duplo fake do seu próprio client de baixo nível).

Este arquivo não repete a cobertura unitária de cada adaptador isoladamente (já em
`infrastructure/anthropic/test_client.py` e `infrastructure/langchain/test_langchain_client.py`);
ele existe só para afirmar que os dois convergem no mesmo comportamento observável.
"""

from __future__ import annotations

from typing import Any

import anthropic
import httpx2
import pytest
from langchain_core.messages import AIMessage

from barber_demo.application.llm import (
    LlmAuthenticationError,
    LlmError,
    LlmMessage,
    LlmRateLimitedError,
    LlmResponse,
    LlmServiceUnavailableError,
    LlmTimeoutError,
    ToolCall,
    ToolSchema,
)
from barber_demo.application.ports import LlmClient
from barber_demo.infrastructure.anthropic.client import AnthropicLlmClient
from barber_demo.infrastructure.langchain.client import LangChainLlmClient

_FAKE_API_KEY = "sk-ant-should-never-appear-anywhere"
_SOME_TOOLS = (ToolSchema(name="get_free_slots", description="...", parameters={"type": "object"}),)
_SOME_MESSAGES = (LlmMessage(role="user", content="oi"),)


# --- duplo fake do SDK `anthropic` (mesmo formato de `infrastructure/anthropic/test_client.py`) ---


class _FakeBlock:
    def __init__(self, type_: str, **kwargs: Any) -> None:
        self.type = type_
        for key, value in kwargs.items():
            setattr(self, key, value)


class _FakeUsage:
    input_tokens = 10
    output_tokens = 5
    cache_creation_input_tokens = 0
    cache_read_input_tokens = 0


class _FakeAnthropicMessage:
    def __init__(self, content: list[_FakeBlock]) -> None:
        self.content = content
        self.usage = _FakeUsage()


class _FakeStream:
    def __init__(
        self, final_message: _FakeAnthropicMessage | None = None, error: Exception | None = None
    ) -> None:
        self._final_message = final_message
        self._error = error

    def __enter__(self) -> _FakeStream:
        if self._error is not None:
            raise self._error
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def get_final_message(self) -> _FakeAnthropicMessage:
        assert self._final_message is not None
        return self._final_message


class _FakeMessagesResource:
    def __init__(self, stream_result: _FakeStream) -> None:
        self._stream_result = stream_result

    def stream(self, **kwargs: Any) -> _FakeStream:
        return self._stream_result


class _FakeAnthropicClient:
    def __init__(self, stream_result: _FakeStream) -> None:
        self.messages = _FakeMessagesResource(stream_result)


def _anthropic_adapter(stream_result: _FakeStream) -> LlmClient:
    return AnthropicLlmClient(
        api_key=_FAKE_API_KEY,
        model="claude-test",
        client=_FakeAnthropicClient(stream_result),  # type: ignore[arg-type]
    )


# --- duplo fake do `ChatAnthropic` (mesmo formato de
# `infrastructure/langchain/test_langchain_client.py`) ---


class _FakeBoundModel:
    def __init__(self, invoke_result: AIMessage | Exception) -> None:
        self._invoke_result = invoke_result

    def invoke(self, messages: list[Any]) -> AIMessage:
        if isinstance(self._invoke_result, Exception):
            raise self._invoke_result
        return self._invoke_result


class _FakeChatModel:
    def __init__(self, invoke_result: AIMessage | Exception) -> None:
        self._invoke_result = invoke_result

    def bind_tools(self, tools: list[dict[str, Any]]) -> _FakeBoundModel:
        return _FakeBoundModel(self._invoke_result)

    def invoke(self, messages: list[Any]) -> AIMessage:
        return _FakeBoundModel(self._invoke_result).invoke(messages)


def _langchain_adapter(invoke_result: AIMessage | Exception) -> LlmClient:
    return LangChainLlmClient(
        api_key=_FAKE_API_KEY,
        model="claude-test",
        chat_model=_FakeChatModel(invoke_result),  # type: ignore[arg-type]
    )


def _ai_message(*, content: str = "", tool_calls: list[dict[str, Any]] | None = None) -> AIMessage:
    message = AIMessage(content=content, tool_calls=tool_calls or [])
    message.usage_metadata = {
        "input_tokens": 10,
        "output_tokens": 5,
        "total_tokens": 15,
        "input_token_details": {"cache_read": 0, "cache_creation": 0},
    }
    return message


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


def test_text_only_response_is_mapped_identically() -> None:
    anthropic_adapter = _anthropic_adapter(
        _FakeStream(
            final_message=_FakeAnthropicMessage(
                content=[_FakeBlock("text", text="Olá! Como posso ajudar?")]
            )
        )
    )
    langchain_adapter = _langchain_adapter(_ai_message(content="Olá! Como posso ajudar?"))

    anthropic_response = anthropic_adapter.complete(_SOME_MESSAGES, _SOME_TOOLS, system="oi")
    langchain_response = langchain_adapter.complete(_SOME_MESSAGES, _SOME_TOOLS, system="oi")

    assert (
        anthropic_response
        == langchain_response
        == LlmResponse(text="Olá! Como posso ajudar?", tool_calls=())
    )


def test_tool_call_response_is_mapped_identically() -> None:
    anthropic_adapter = _anthropic_adapter(
        _FakeStream(
            final_message=_FakeAnthropicMessage(
                content=[
                    _FakeBlock(
                        "tool_use",
                        id="toolu_1",
                        name="get_free_slots",
                        input={"date": "2026-06-19"},
                    )
                ]
            )
        )
    )
    langchain_adapter = _langchain_adapter(
        _ai_message(
            tool_calls=[
                {
                    "name": "get_free_slots",
                    "args": {"date": "2026-06-19"},
                    "id": "toolu_1",
                    "type": "tool_call",
                }
            ]
        )
    )

    anthropic_response = anthropic_adapter.complete(_SOME_MESSAGES, _SOME_TOOLS)
    langchain_response = langchain_adapter.complete(_SOME_MESSAGES, _SOME_TOOLS)

    expected = LlmResponse(
        text="",
        tool_calls=(
            ToolCall(id="toolu_1", name="get_free_slots", arguments={"date": "2026-06-19"}),
        ),
    )
    assert anthropic_response == expected
    assert langchain_response == expected


@pytest.mark.parametrize(
    ("anthropic_error", "langchain_error", "expected"),
    [
        (
            lambda: _api_status_error(anthropic.AuthenticationError, 401),
            lambda: _api_status_error(anthropic.AuthenticationError, 401),
            LlmAuthenticationError,
        ),
        (
            lambda: _api_status_error(anthropic.RateLimitError, 429),
            lambda: _api_status_error(anthropic.RateLimitError, 429),
            LlmRateLimitedError,
        ),
        (
            lambda: _api_status_error(anthropic.InternalServerError, 500),
            lambda: _api_status_error(anthropic.InternalServerError, 500),
            LlmServiceUnavailableError,
        ),
        (
            lambda: _api_status_error(anthropic.OverloadedError, 529),
            lambda: _api_status_error(anthropic.OverloadedError, 529),
            LlmServiceUnavailableError,
        ),
        (
            lambda: anthropic.APITimeoutError(
                request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
            ),
            lambda: anthropic.APITimeoutError(
                request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
            ),
            LlmTimeoutError,
        ),
        (
            lambda: anthropic.APIConnectionError(
                message="conexão recusada",
                request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"),
            ),
            lambda: anthropic.APIConnectionError(
                message="conexão recusada",
                request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"),
            ),
            LlmServiceUnavailableError,
        ),
    ],
    ids=["authentication", "rate_limited", "server_error", "overloaded", "timeout", "connection"],
)
def test_sdk_errors_are_mapped_to_the_same_llm_error_on_both_adapters(
    anthropic_error: Any, langchain_error: Any, expected: type[LlmError]
) -> None:
    """`langchain_anthropic` só re-levanta o mesmo erro do SDK `anthropic` (ver docstring
    de `infrastructure/langchain/client.py`): por isso o mesmo tipo de exceção simulado
    em cada duplo deve virar a MESMA subclasse de `LlmError` nos dois adaptadores."""
    anthropic_adapter = _anthropic_adapter(_FakeStream(error=anthropic_error()))
    langchain_adapter = _langchain_adapter(langchain_error())

    with pytest.raises(expected):
        anthropic_adapter.complete(_SOME_MESSAGES, ())
    with pytest.raises(expected):
        langchain_adapter.complete(_SOME_MESSAGES, ())
