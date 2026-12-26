"""Fakes de teste para o G1: `LlmClient` roteirizado e ports em memória.

Nenhum deles fala com rede, banco ou chave — é o ponto do ticket ("sem depender de
API, banco nem embeddings"). Compartilhados entre `test_service.py` e qualquer outro
teste do pacote `agent`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from barber_demo.application.llm import LlmMessage, LlmResponse, ToolResult, ToolSchema
from barber_demo.domain.retrieval_result import RetrievalResult


@dataclass(frozen=True, slots=True)
class RecordedLlmCall:
    """Uma chamada capturada a `LlmClient.complete`, para os testes inspecionarem."""

    system: str
    messages: tuple[LlmMessage, ...]
    tools: tuple[ToolSchema, ...]


class ScriptedLlmClient:
    """`LlmClient` que devolve, em ordem, as respostas de `script` — nunca decide
    nada sozinho. Fica sem roteiro → levanta (erro de teste mal escrito, não um
    `upstream_error` do agente)."""

    def __init__(self, script: Sequence[LlmResponse]) -> None:
        self._script = list(script)
        self.calls: list[RecordedLlmCall] = []

    def complete(
        self,
        messages: Sequence[LlmMessage],
        tools: Sequence[ToolSchema],
        *,
        system: str = "",
    ) -> LlmResponse:
        self.calls.append(
            RecordedLlmCall(system=system, messages=tuple(messages), tools=tuple(tools))
        )
        if not self._script:
            raise AssertionError("ScriptedLlmClient ficou sem respostas roteirizadas")
        return self._script.pop(0)


class RaisingLlmClient:
    """`LlmClient` que sempre falha, para testar o `ErrorEvent` de `upstream_error`."""

    def __init__(self, error: Exception) -> None:
        self._error = error

    def complete(
        self,
        messages: Sequence[LlmMessage],
        tools: Sequence[ToolSchema],
        *,
        system: str = "",
    ) -> LlmResponse:
        raise self._error


class RecordingToolExecutor:
    """`ToolExecutor` com um `ToolResult` fixo por nome de ferramenta, que registra
    cada chamada (`session_id`, nome, argumentos — nessa ordem) em `calls`."""

    def __init__(
        self,
        responses: Mapping[str, ToolResult] | None = None,
        default: ToolResult | None = None,
    ) -> None:
        self._responses = dict(responses or {})
        self._default = default or ToolResult(ok=False, error="unknown_tool")
        self.calls: list[tuple[str, str, dict[str, object]]] = []

    def execute(
        self, session_id: str, name: str, arguments: Mapping[str, object]
    ) -> ToolResult:
        self.calls.append((session_id, name, dict(arguments)))
        return self._responses.get(name, self._default)


@dataclass(slots=True)
class ScriptedRetriever:
    """`Retriever` que sempre devolve `results`, independente da pergunta — o
    threshold/recusa de verdade é do R3; aqui só se finge que ele já decidiu."""

    results: Sequence[RetrievalResult] = field(default_factory=tuple)
    queries: list[str] = field(default_factory=list)

    def retrieve(self, query: str, top_k: int) -> Sequence[RetrievalResult]:
        self.queries.append(query)
        return self.results


class RaisingToolExecutor:
    """`ToolExecutor` que sempre levanta — simula um bug no adaptador real (G3) para
    provar que o loop não propaga, mesmo quando a ferramenta não respeita a regra de
    "nunca estourar exceção" (`docs/arquitetura-demo.md` §4.2)."""

    def __init__(self, error: Exception) -> None:
        self._error = error

    def execute(
        self, session_id: str, name: str, arguments: Mapping[str, object]
    ) -> ToolResult:
        raise self._error


class RaisingRetriever:
    """`Retriever` que sempre falha — para testar que uma falha fora do `LlmClient`
    (ex.: pgvector indisponível) também vira `ErrorEvent`, nunca uma exceção."""

    def __init__(self, error: Exception) -> None:
        self._error = error

    def retrieve(self, query: str, top_k: int) -> Sequence[RetrievalResult]:
        raise self._error


@dataclass(frozen=True, slots=True)
class FixedClock:
    """`Clock` com um `now()` fixo, para determinismo nos testes e nos evals."""

    fixed_now: datetime

    def now(self) -> datetime:
        return self.fixed_now
