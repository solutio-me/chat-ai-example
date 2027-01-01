"""Implementação do port `LlmClient` (ticket #61, L2) sobre `langchain-anthropic`
(`ChatAnthropic.bind_tools(...).invoke(...)`, síncrono), atrás do MESMO port que
`infrastructure.anthropic.AnthropicLlmClient` (SDK direto da Anthropic) — ver D3 na
memória do projeto "langchain-migracao-plano-decisoes". Único módulo do projeto que
conhece o formato do LangChain; o resto do código (G1, G3, evals) só conhece
`application.llm.LlmMessage`/`LlmResponse`, como já valia para o adaptador do SDK.

Decisões herdadas do `AnthropicLlmClient` e preservadas aqui (mesmas razões, ver
docstring de `infrastructure/anthropic/client.py`):

- **Sem `temperature`**: `ChatAnthropic` é construído com `temperature=None`
  explicitamente (o campo já nasce `None`, mas o valor explícito documenta a regra
  do ticket) — o modelo configurado rejeita amostragem com HTTP 400.
- **Síncrono, sem `.stream()` do LangChain**: `model.invoke(...)` chama
  `ChatAnthropic._generate` (não-streaming do ponto de vista do LangChain; o SDK por
  baixo ainda decide por conta própria). O streaming token-a-token do SSE de `/chat`
  continua sendo responsabilidade do loop do agente (G1), não deste adaptador — o
  ticket pede explicitamente para NÃO usar `.stream()` do LangChain aqui.
- **Sem `effort`/`output_config`**: não é exposto pelo `ChatAnthropic` desta forma
  de uso (nem enviado por padrão), então nada a configurar para mantê-lo ausente.

Mapeamento de erros: `langchain_anthropic` só re-levanta o mesmo erro do SDK
`anthropic`, ou uma subclasse sua (`AnthropicAuthenticationError` etc. herdam de
`anthropic.AuthenticationError` e companhia — confirmado na fonte instalada,
`langchain_anthropic.chat_models._handle_anthropic_api_error`), nunca um tipo
próprio desacoplado. O mesmo encadeamento de `except` do `AnthropicLlmClient`
funciona aqui sem alteração.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Any

import anthropic
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.messages.tool import ToolCall as LangChainToolCall
from pydantic import SecretStr

from barber_demo.application.llm import (
    LlmAuthenticationError,
    LlmConfigurationError,
    LlmMessage,
    LlmRateLimitedError,
    LlmResponse,
    LlmServiceUnavailableError,
    LlmTimeoutError,
    ToolCall,
    ToolSchema,
)

logger = logging.getLogger(__name__)

_DEFAULT_MAX_OUTPUT_TOKENS = 4096
_DEFAULT_MAX_RETRIES = 2
_DEFAULT_TIMEOUT_SECONDS = 30.0


class LangChainLlmClient:
    """Implementação de `application.ports.LlmClient` sobre `ChatAnthropic`.

    `model` nunca tem um valor padrão fixo no código (vem de `ANTHROPIC_MODEL`, lido
    por quem monta este client) — construir com modelo vazio levanta
    `LlmConfigurationError` na hora, igual ao `AnthropicLlmClient`.
    """

    def __init__(
        self,
        *,
        api_key: str | None,
        model: str,
        chat_model: ChatAnthropic | None = None,
        max_output_tokens: int = _DEFAULT_MAX_OUTPUT_TOKENS,
        max_retries: int = _DEFAULT_MAX_RETRIES,
        timeout: float = _DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        if not model:
            raise LlmConfigurationError(
                "ANTHROPIC_MODEL não configurado: esperado um model id vindo do "
                "ambiente, nunca fixo no código"
            )
        self._model = model
        # `ChatAnthropic` é um `BaseModel` do pydantic: seus campos só expõem o
        # nome do alias ao mypy (`model_name`, `max_tokens_to_sample`), mesmo com
        # `populate_by_name=True` permitindo o nome do campo em runtime — por isso
        # os kwargs abaixo usam os aliases, não os nomes "bonitos" da classe.
        # `stop=None` é explícito porque o mypy trata o default posicional de
        # `Field(None, alias="stop")` como se o argumento fosse obrigatório.
        self._chat_model = chat_model or ChatAnthropic(
            model_name=model,
            api_key=SecretStr(api_key) if api_key else SecretStr(""),
            temperature=None,
            max_tokens_to_sample=max_output_tokens,
            max_retries=max_retries,
            timeout=timeout,
            stop=None,
        )

    def complete(
        self,
        messages: Sequence[LlmMessage],
        tools: Sequence[ToolSchema],
        *,
        system: str = "",
    ) -> LlmResponse:
        lc_messages = _build_messages(messages, system=system)
        model = (
            self._chat_model.bind_tools(_to_langchain_tools(tools)) if tools else self._chat_model
        )
        try:
            response = model.invoke(lc_messages)
        except anthropic.AuthenticationError as exc:
            raise LlmAuthenticationError(_safe_message(exc)) from exc
        except anthropic.RateLimitError as exc:
            raise LlmRateLimitedError(_safe_message(exc)) from exc
        except anthropic.APITimeoutError as exc:
            # Subclasse de APIConnectionError: precisa vir antes dele na cadeia.
            raise LlmTimeoutError("tempo esgotado ao chamar o modelo") from exc
        except anthropic.InternalServerError as exc:
            # Cobre também `OverloadedError` (529), subclasse desta.
            raise LlmServiceUnavailableError(_safe_message(exc)) from exc
        except anthropic.APIConnectionError as exc:
            raise LlmServiceUnavailableError("falha de conexão com a Anthropic") from exc
        except anthropic.APIStatusError as exc:
            # Qualquer outro status (400/403/404/413...) não deveria ocorrer com
            # schemas válidos; mapeado para o mesmo erro genérico, nunca propagado cru.
            raise LlmServiceUnavailableError(_safe_message(exc)) from exc

        _log_usage(response.usage_metadata)
        return _parse_response(response)


def _safe_message(exc: anthropic.APIStatusError) -> str:
    """Mensagem segura para log/exceção: só o texto de erro já interpretado pelo SDK
    (as subclasses do `langchain_anthropic` também carregam `.message`), nunca
    `exc.request`/`exc.response` crus (que carregam o cabeçalho `x-api-key`)."""
    return getattr(exc, "message", None) or exc.__class__.__name__


def _log_usage(usage: Mapping[str, Any] | None) -> None:
    if usage is None:
        return
    details = usage.get("input_token_details") or {}
    logger.info(
        "llm.usage",
        extra={
            "fields": {
                "input_tokens": usage.get("input_tokens"),
                "output_tokens": usage.get("output_tokens"),
                "cache_creation_input_tokens": details.get("cache_creation"),
                "cache_read_input_tokens": details.get("cache_read"),
            }
        },
    )


def _to_langchain_tools(tools: Sequence[ToolSchema]) -> list[dict[str, Any]]:
    """Formato Anthropic nativo (`name`/`description`/`input_schema`), aceito
    diretamente por `ChatAnthropic.bind_tools` sem conversão intermediária."""
    return [
        {"name": tool.name, "description": tool.description, "input_schema": dict(tool.parameters)}
        for tool in tools
    ]


def _build_messages(messages: Sequence[LlmMessage], *, system: str) -> list[BaseMessage]:
    """Traduz `LlmMessage` para mensagens do LangChain.

    `role="tool"` vira `ToolMessage`: o `langchain_anthropic` funde automaticamente
    `ToolMessage`s consecutivas numa única mensagem `user` com vários blocos
    `tool_result` (ver `_merge_messages` na fonte instalada) — preservando o mesmo
    requisito que o `AnthropicLlmClient` implementa à mão: chamadas de ferramenta
    paralelas (vários `tool_call_id` seguidos) precisam ir numa ÚNICA mensagem
    `user`, nunca espalhadas em mensagens separadas — devolvê-las espalhadas ensina
    o modelo a parar de fazer chamadas paralelas.
    """
    lc_messages: list[BaseMessage] = []
    if system:
        # Ordem de renderização da API é tools -> system -> messages: um único
        # breakpoint no fim do bloco de `system` cobre tools + system juntos. O
        # `langchain_anthropic` hasteia a primeira `SystemMessage` da lista para o
        # parâmetro `system` do request, preservando os blocos com `cache_control`
        # tal como estão (`_format_system_content`/`_format_text_block`).
        lc_messages.append(
            SystemMessage(
                content=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
            )
        )

    for message in messages:
        if message.role == "tool":
            if message.tool_call_id is None:
                raise ValueError("LlmMessage com role='tool' sem tool_call_id")
            lc_messages.append(
                ToolMessage(content=message.content, tool_call_id=message.tool_call_id)
            )
        elif message.role == "assistant" and message.tool_calls:
            lc_messages.append(
                AIMessage(
                    content=message.content,
                    tool_calls=[
                        {
                            "name": call.name,
                            "args": dict(call.arguments),
                            "id": call.id,
                            "type": "tool_call",
                        }
                        for call in message.tool_calls
                    ],
                )
            )
        elif message.role == "assistant":
            lc_messages.append(AIMessage(content=message.content))
        else:
            lc_messages.append(HumanMessage(content=message.content))

    return lc_messages


def _parse_response(message: AIMessage) -> LlmResponse:
    text_parts: list[str] = []
    content = message.content
    if isinstance(content, str):
        if content:
            text_parts.append(content)
    else:
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                text_parts.append(block.get("text", ""))

    tool_calls = tuple(_to_tool_call(call) for call in message.tool_calls)
    return LlmResponse(text="".join(text_parts), tool_calls=tool_calls)


def _to_tool_call(call: LangChainToolCall) -> ToolCall:
    call_id = call["id"]
    if call_id is None:
        raise ValueError("tool_call do LangChain sem id")
    return ToolCall(id=call_id, name=call["name"], arguments=_as_mapping(call["args"]))


def _as_mapping(value: object) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    raise ValueError(f"tool_call.args inesperado (esperado objeto JSON): {type(value)!r}")
