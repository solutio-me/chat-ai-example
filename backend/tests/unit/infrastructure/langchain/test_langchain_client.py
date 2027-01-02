"""Testes unitários do adaptador `LangChainLlmClient` (L2, #61) com `chat_model`
simulado ou um `ChatAnthropic` real só para formatação de payload: nenhum teste aqui
faz chamada de rede (sem `ANTHROPIC_API_KEY`/`ANTHROPIC_MODEL`, sem marcador `live`).

Dois estilos de duplo:
- `_FakeChatModel`: substitui inteiramente `ChatAnthropic` para testar o que
  `LangChainLlmClient` FAZ com ele (quais tools passa pro `bind_tools`, como reage a
  um erro do `.invoke()`) — espelha `_FakeAnthropicClient` do teste do G2.
- Um `ChatAnthropic` real (com `api_key` falsa, nunca usada: nenhuma chamada sai da
  máquina) só para formatar o payload via `_get_request_payload`, provando que o que
  `_build_messages`/`_to_langchain_tools` produzem sobrevive intacto ao `langchain_anthropic`
  de verdade (cache_control, fusão de tool_results paralelos, ausência de temperature).
"""

from __future__ import annotations

from typing import Any

import anthropic
import httpx2
import pytest
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage
from pydantic import SecretStr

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
from barber_demo.infrastructure.langchain import client as langchain_client_module
from barber_demo.infrastructure.langchain.client import LangChainLlmClient

_FAKE_API_KEY = "sk-ant-should-never-appear-anywhere"

_SOME_TOOLS = (ToolSchema(name="get_free_slots", description="...", parameters={"type": "object"}),)
_SOME_MESSAGES = (LlmMessage(role="user", content="oi"),)


class _FakeBoundModel:
    """O que `ChatAnthropic.bind_tools(...)` devolveria, simulado."""

    def __init__(self, invoke_result: AIMessage | Exception) -> None:
        self._invoke_result = invoke_result

    def invoke(self, messages: list[Any]) -> AIMessage:
        if isinstance(self._invoke_result, Exception):
            raise self._invoke_result
        return self._invoke_result


class _FakeChatModel:
    """Substitui `ChatAnthropic` por inteiro: injetado via `chat_model=` no construtor."""

    def __init__(self, invoke_result: AIMessage | Exception) -> None:
        self._invoke_result = invoke_result
        self.bind_tools_called_with: list[dict[str, Any]] | None = None

    def bind_tools(self, tools: list[dict[str, Any]]) -> _FakeBoundModel:
        self.bind_tools_called_with = tools
        return _FakeBoundModel(self._invoke_result)

    def invoke(self, messages: list[Any]) -> AIMessage:
        # Caminho sem tools: `complete()` chama `self._chat_model.invoke(...)` direto.
        return _FakeBoundModel(self._invoke_result).invoke(messages)


def _ai_message(*, content: str = "", tool_calls: list[dict[str, Any]] | None = None) -> AIMessage:
    message = AIMessage(content=content, tool_calls=tool_calls or [])
    message.usage_metadata = {
        "input_tokens": 10,
        "output_tokens": 5,
        "total_tokens": 15,
        "input_token_details": {"cache_read": 0, "cache_creation": 0},
    }
    return message


def _client_for(invoke_result: AIMessage | Exception) -> tuple[LangChainLlmClient, _FakeChatModel]:
    fake = _FakeChatModel(invoke_result)
    adapter = LangChainLlmClient(api_key=_FAKE_API_KEY, model="claude-test", chat_model=fake)  # type: ignore[arg-type]
    return adapter, fake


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


def test_configuration_error_when_model_is_empty() -> None:
    with pytest.raises(LlmConfigurationError):
        LangChainLlmClient(api_key=_FAKE_API_KEY, model="")


def test_success_returns_text_and_logs_cache_usage(caplog: pytest.LogCaptureFixture) -> None:
    adapter, _ = _client_for(_ai_message(content="Olá! Como posso ajudar?"))

    with caplog.at_level("INFO"):
        response = adapter.complete(_SOME_MESSAGES, _SOME_TOOLS, system="prefixo estável")

    assert response.text == "Olá! Como posso ajudar?"
    assert response.tool_calls == ()
    assert any(record.message == "llm.usage" for record in caplog.records)


def test_success_with_tool_call_returns_structured_call() -> None:
    adapter, _ = _client_for(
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

    response = adapter.complete(_SOME_MESSAGES, _SOME_TOOLS)

    assert response.text == ""
    assert response.tool_calls == (
        ToolCall(id="toolu_1", name="get_free_slots", arguments={"date": "2026-06-19"}),
    )


def test_bind_tools_receives_anthropic_native_tool_format() -> None:
    adapter, fake = _client_for(_ai_message(content="ok"))

    adapter.complete(_SOME_MESSAGES, _SOME_TOOLS)

    assert fake.bind_tools_called_with == [
        {"name": "get_free_slots", "description": "...", "input_schema": {"type": "object"}}
    ]


def test_invalid_api_key_raises_llm_authentication_error_without_leaking_key() -> None:
    adapter, _ = _client_for(_api_status_error(anthropic.AuthenticationError, 401))

    with pytest.raises(LlmAuthenticationError) as exc_info:
        adapter.complete(_SOME_MESSAGES, ())

    assert _FAKE_API_KEY not in str(exc_info.value)


def test_rate_limited_raises_llm_rate_limited_error() -> None:
    adapter, _ = _client_for(_api_status_error(anthropic.RateLimitError, 429))

    with pytest.raises(LlmRateLimitedError):
        adapter.complete(_SOME_MESSAGES, ())


def test_server_error_raises_llm_service_unavailable_error() -> None:
    adapter, _ = _client_for(_api_status_error(anthropic.InternalServerError, 500))

    with pytest.raises(LlmServiceUnavailableError):
        adapter.complete(_SOME_MESSAGES, ())


def test_overloaded_also_raises_llm_service_unavailable_error() -> None:
    adapter, _ = _client_for(_api_status_error(anthropic.OverloadedError, 529))

    with pytest.raises(LlmServiceUnavailableError):
        adapter.complete(_SOME_MESSAGES, ())


def test_timeout_raises_llm_timeout_error() -> None:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    adapter, _ = _client_for(anthropic.APITimeoutError(request=request))

    with pytest.raises(LlmTimeoutError):
        adapter.complete(_SOME_MESSAGES, ())


def test_connection_error_raises_llm_service_unavailable_error() -> None:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    error = anthropic.APIConnectionError(message="conexão recusada", request=request)
    adapter, _ = _client_for(error)

    with pytest.raises(LlmServiceUnavailableError):
        adapter.complete(_SOME_MESSAGES, ())


def test_tool_call_with_non_mapping_args_raises_plain_value_error() -> None:
    """Paridade com `AnthropicLlmClient`: `_as_mapping` levanta `ValueError` cru, fora
    da cadeia de `except anthropic.*` (não é mapeado para nenhuma subclasse de `LlmError`).

    Na prática, o próprio `langchain_core` valida `tool_calls[i]["args"]` como `dict`
    na construção normal de `AIMessage` (`pydantic.ValidationError` antes mesmo de
    chegar em `_parse_response`) — por isso este teste usa `model_construct` para
    contornar essa validação e exercitar `_as_mapping` como defesa em profundidade,
    do mesmo jeito que o `AnthropicLlmClient` se protege contra um `tool_use.input`
    malformado que o SDK da Anthropic não valida.
    """
    message = AIMessage.model_construct(
        content="",
        tool_calls=[
            {
                "name": "get_free_slots",
                "args": "não é um objeto",
                "id": "toolu_1",
                "type": "tool_call",
            }
        ],
    )
    message.usage_metadata = None
    adapter, _ = _client_for(message)

    with pytest.raises(ValueError, match="tool_call.args inesperado"):
        adapter.complete(_SOME_MESSAGES, _SOME_TOOLS)


def test_parse_response_ignores_non_dict_content_blocks() -> None:
    message = AIMessage(content=["bloco não reconhecido", {"type": "text", "text": "ola"}])
    message.usage_metadata = None

    response = langchain_client_module._parse_response(message)

    assert response.text == "ola"


def _real_chat_model() -> ChatAnthropic:
    return ChatAnthropic(
        model_name="claude-test",
        api_key=SecretStr(_FAKE_API_KEY),
        temperature=None,
        max_tokens_to_sample=4096,
        max_retries=2,
        timeout=30.0,
        stop=None,
    )


def test_request_payload_has_cache_control_and_tools() -> None:
    """Formatação do payload (cache_control, tools) — a ausência de
    `temperature`/`effort`/`output_config` é responsabilidade do teste abaixo, que usa
    o `ChatAnthropic` que o PRÓPRIO `LangChainLlmClient` constrói, não este duplo
    paralelo (`_real_chat_model`, só para formatação)."""
    lc_messages = langchain_client_module._build_messages(
        _SOME_MESSAGES, system="você é o atendente da Barber House"
    )
    formatted_tools = langchain_client_module._to_langchain_tools(_SOME_TOOLS)

    payload = _real_chat_model()._get_request_payload(lc_messages, tools=formatted_tools)

    assert payload["system"] == [
        {
            "type": "text",
            "text": "você é o atendente da Barber House",
            "cache_control": {"type": "ephemeral"},
        }
    ]
    assert payload["tools"] == [
        {"name": "get_free_slots", "description": "...", "input_schema": {"type": "object"}}
    ]


def test_adapter_chat_model_request_payload_has_no_temperature_effort_or_output_config() -> None:
    """Ticket L6 (#65), adição do PM (02/01): o teste anterior formatava o payload com
    um `ChatAnthropic` paralelo (`_real_chat_model`), nunca o que
    `LangChainLlmClient.__init__` de fato constrói — uma mutação `temperature=None`
    → `temperature=0.0` no adaptador passava despercebida (os 35 testes da época
    continuavam verdes). Este teste usa `adapter._chat_model`, o `ChatAnthropic`
    construído pelo PRÓPRIO adaptador (sem injetar `chat_model=`), então uma mutação
    real no `__init__` aparece aqui.

    Também confere `extra_body`: no SDK `anthropic>=1` instalado neste projeto (2.x),
    `temperature`/`top_p`/`top_k` não somem do payload quando definidos — são
    REALOCADOS para `extra_body` (`_route_unsupported_sampling_params`, em
    `langchain_anthropic._sdk_compat`), nunca removidos. Checar só o nível raiz do
    payload teria deixado a MESMA mutação passar despercebida de outro jeito. Prova de
    que nenhuma das duas asserções é vazia: o teste seguinte."""
    adapter = LangChainLlmClient(api_key=_FAKE_API_KEY, model="claude-test")
    lc_messages = langchain_client_module._build_messages(_SOME_MESSAGES, system="")
    formatted_tools = langchain_client_module._to_langchain_tools(_SOME_TOOLS)

    payload = adapter._chat_model._get_request_payload(lc_messages, tools=formatted_tools)

    assert "temperature" not in payload
    assert "effort" not in payload
    assert "output_config" not in payload
    assert "temperature" not in payload.get("extra_body", {})


def test_temperature_zero_would_have_failed_the_guard_above() -> None:
    """Prova de mutação (PM, 02/01): sem este teste, as asserções do teste acima
    poderiam ser vazias (sempre verdadeiras, não importa o que o adaptador construa).
    Um `ChatAnthropic` com `temperature=0.0` — o que `LangChainLlmClient` teria se a
    mutação `temperature=None` → `temperature=0.0` estivesse no código — confirma que
    o valor explícito aparece no payload: não no nível raiz (`anthropic>=1` realoca
    `temperature` para `extra_body`, nunca o deixa lá), mas dentro de
    `payload["extra_body"]`. É essa chave que o teste acima (`"temperature" not in
    payload.get("extra_body", {})`) detectaria se a mutação reaparecesse no
    adaptador — confirmado rodando este teste de ponta a cabeça: `payload["temperature"]`
    (sem `extra_body`) levanta `KeyError`, nunca é `0.0` diretamente."""
    mutated_chat_model = ChatAnthropic(
        model_name="claude-test",
        api_key=SecretStr(_FAKE_API_KEY),
        temperature=0.0,
        max_tokens_to_sample=4096,
        max_retries=2,
        timeout=30.0,
        stop=None,
    )
    lc_messages = langchain_client_module._build_messages(_SOME_MESSAGES, system="")

    payload = mutated_chat_model._get_request_payload(lc_messages)

    assert "temperature" not in payload
    assert payload["extra_body"]["temperature"] == 0.0


def test_request_payload_omits_system_block_when_prefix_is_empty() -> None:
    lc_messages = langchain_client_module._build_messages(_SOME_MESSAGES, system="")

    payload = _real_chat_model()._get_request_payload(lc_messages)

    assert "system" not in payload
    assert "tools" not in payload


def test_groups_consecutive_tool_results_into_a_single_user_message() -> None:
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
    lc_messages = langchain_client_module._build_messages(history, system="")

    payload = _real_chat_model()._get_request_payload(lc_messages)

    sent = payload["messages"]
    assert sent[-1] == {
        "role": "user",
        "content": [
            {
                "type": "tool_result",
                "content": '{"slots": []}',
                "tool_use_id": "toolu_1",
                "is_error": False,
            },
            {
                "type": "tool_result",
                "content": '{"slots": []}',
                "tool_use_id": "toolu_2",
                "is_error": False,
            },
        ],
    }
    assistant_msgs = [m for m in sent if m["role"] == "assistant"]
    tool_use_blocks = [
        b for m in assistant_msgs for b in m["content"] if b.get("type") == "tool_use"
    ]
    assert len(tool_use_blocks) == 2
