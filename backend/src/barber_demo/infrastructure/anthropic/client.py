"""Implementação real do port `LlmClient` (ticket G2, #21) sobre o SDK oficial da
Anthropic (`anthropic`). Único módulo do projeto que conhece o formato bruto do SDK —
o resto do código (G1, G3, evals) só conhece `application.llm.LlmMessage`/`LlmResponse`.

Decisões registradas (ver ticket #21 e a memória do projeto "barber-house-demo"):

- **Sem `temperature`**: o SDK 2.x nem expõe mais o parâmetro em `messages.stream()` —
  todo modelo corrente (Opus/Sonnet/Haiku 5.x, Fable, Mythos) rejeita amostragem com
  HTTP 400. "Temperatura 0" do ticket não é mais um parâmetro de request válido nesta
  geração de modelos. Isso não muda a estratégia de determinismo do projeto: os evals
  já afirmam COMPORTAMENTO (mesma ferramenta+args, mesma recusa), nunca texto exato —
  ver nota "Determinismo" na memória do projeto — então a ausência do parâmetro não
  enfraquece nada que os evals dependam.
- **Retentativas via o próprio SDK** (`max_retries` no construtor do client), não um
  loop manual: é a prática recomendada atual (o SDK já decide quando retentar é útil)
  e evita uma tempestade de retries duplicados por cima dos dele.
- **Streaming interno**: a chamada usa `client.messages.stream(...)` +
  `get_final_message()` em vez de `create()`, para nunca estourar o timeout de
  requests não-streaming do SDK em `max_tokens` alto. A resposta ainda volta inteira
  (`LlmResponse`) — o streaming token-a-token do SSE de `/chat` é responsabilidade do
  loop do agente (G1) sobre o texto já pronto, não deste adaptador.
- **Sem `output_config` nenhum** (nem `effort`): o teste `live` mostrou que o modelo
  configurado via `ANTHROPIC_MODEL` neste projeto rejeita `effort` com 400 ("This model
  does not support the effort parameter"), então enviá-lo quebra a compatibilidade com
  justamente o modelo que o usuário escolheu — e o ticket pede modelo configurável por
  env, não um fixo que aceite todo parâmetro novo. Deixar o request sem `output_config`
  funciona em qualquer geração de modelo.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Any

import anthropic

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


class AnthropicLlmClient:
    """Implementação de `application.ports.LlmClient` sobre o SDK da Anthropic.

    `model` nunca tem um valor padrão fixo no código (vem de `ANTHROPIC_MODEL`, lido
    por quem monta este client) — construir com modelo vazio levanta `LlmConfigurationError`
    na hora, em vez de deixar a primeira chamada falhar com um 404 confuso.
    """

    def __init__(
        self,
        *,
        api_key: str | None,
        model: str,
        client: anthropic.Anthropic | None = None,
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
        self._max_output_tokens = max_output_tokens
        self._client = client or anthropic.Anthropic(
            api_key=api_key, max_retries=max_retries, timeout=timeout
        )

    def complete(
        self,
        messages: Sequence[LlmMessage],
        tools: Sequence[ToolSchema],
        *,
        system: str = "",
    ) -> LlmResponse:
        request = _build_request(
            model=self._model,
            max_output_tokens=self._max_output_tokens,
            messages=messages,
            tools=tools,
            system=system,
        )
        try:
            with self._client.messages.stream(**request) as stream:
                response = stream.get_final_message()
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

        _log_usage(response.usage)
        return _parse_response(response)


def _safe_message(exc: anthropic.APIStatusError) -> str:
    """Mensagem segura para log/exceção: só o texto de erro já interpretado pelo SDK,
    nunca `exc.request`/`exc.response` crus (que carregam o cabeçalho `x-api-key`)."""
    return getattr(exc, "message", None) or exc.__class__.__name__


def _log_usage(usage: anthropic.types.Usage) -> None:
    logger.info(
        "llm.usage",
        extra={
            "fields": {
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "cache_creation_input_tokens": usage.cache_creation_input_tokens,
                "cache_read_input_tokens": usage.cache_read_input_tokens,
            }
        },
    )


def _build_request(
    *,
    model: str,
    max_output_tokens: int,
    messages: Sequence[LlmMessage],
    tools: Sequence[ToolSchema],
    system: str,
) -> dict[str, Any]:
    request: dict[str, Any] = {
        "model": model,
        "max_tokens": max_output_tokens,
        "messages": _to_anthropic_messages(messages),
    }
    if tools:
        request["tools"] = [_to_anthropic_tool(tool) for tool in tools]
    if system:
        # Ordem de renderização da API é tools -> system -> messages: um único
        # breakpoint no fim do bloco de `system` cobre tools + system juntos
        # (ver shared/prompt-caching.md do skill claude-api).
        request["system"] = [
            {"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}
        ]
    return request


def _to_anthropic_tool(tool: ToolSchema) -> dict[str, Any]:
    return {
        "name": tool.name,
        "description": tool.description,
        "input_schema": dict(tool.parameters),
    }


def _to_anthropic_messages(messages: Sequence[LlmMessage]) -> list[dict[str, Any]]:
    """Traduz `LlmMessage` para o formato de mensagens da Anthropic.

    `role="tool"` não existe na API: cada resultado de ferramenta vira um bloco
    `tool_result` dentro de uma mensagem `user`. Chamadas paralelas (vários `tool_call_id`
    seguidos) precisam ir numa ÚNICA mensagem `user` — devolvê-las espalhadas ensina o
    modelo a parar de fazer chamadas paralelas (ver shared/tool-use-concepts.md).
    """
    result: list[dict[str, Any]] = []
    pending_tool_results: list[dict[str, Any]] = []

    def flush_tool_results() -> None:
        if pending_tool_results:
            result.append({"role": "user", "content": list(pending_tool_results)})
            pending_tool_results.clear()

    for message in messages:
        if message.role == "tool":
            if message.tool_call_id is None:
                raise ValueError("LlmMessage com role='tool' sem tool_call_id")
            pending_tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": message.tool_call_id,
                    "content": message.content,
                }
            )
            continue

        flush_tool_results()

        if message.role == "assistant" and message.tool_calls:
            content: list[dict[str, Any]] = []
            if message.content:
                content.append({"type": "text", "text": message.content})
            content.extend(
                {
                    "type": "tool_use",
                    "id": call.id,
                    "name": call.name,
                    "input": dict(call.arguments),
                }
                for call in message.tool_calls
            )
            result.append({"role": "assistant", "content": content})
        else:
            result.append({"role": message.role, "content": message.content})

    flush_tool_results()
    return result


def _parse_response(message: anthropic.types.Message) -> LlmResponse:
    text_parts: list[str] = []
    tool_calls: list[ToolCall] = []
    for block in message.content:
        if block.type == "text":
            text_parts.append(block.text)
        elif block.type == "tool_use":
            tool_calls.append(
                ToolCall(id=block.id, name=block.name, arguments=_as_mapping(block.input))
            )
    return LlmResponse(text="".join(text_parts), tool_calls=tuple(tool_calls))


def _as_mapping(value: object) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    raise ValueError(f"tool_use.input inesperado (esperado objeto JSON): {type(value)!r}")
