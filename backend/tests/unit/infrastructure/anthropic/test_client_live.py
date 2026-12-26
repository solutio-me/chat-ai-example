"""Teste `live` do adaptador Anthropic (G2, #21): uma chamada real à API, com a chave
do usuário. Pulado automaticamente sem `ANTHROPIC_API_KEY`/`ANTHROPIC_MODEL` no
ambiente — nunca falha o `make test` de quem não tem a chave configurada.

Critério de aceite do ticket: "devolve uma resposta e mostra cache criado na 1ª
chamada e lido na 2ª". O prefixo de sistema usado aqui é deliberadamente repetitivo e
longo o bastante para passar do mínimo cacheável dos modelos correntes (512 tokens).
"""

from __future__ import annotations

import os
import uuid

import pytest

from barber_demo.application.llm import LlmMessage
from barber_demo.infrastructure.anthropic.client import AnthropicLlmClient

# O sufixo com um uuid por execução dá a cada rodada do teste seu próprio namespace de
# cache: sem ele, duas rodadas seguidas dentro da TTL do cache (~5 min) reusam o cache
# da rodada anterior e a 1ª chamada desta rodada aparenta nunca ter criado cache.
_STABLE_SYSTEM_PREFIX = (
    "Você é o atendente fictício da Barber House, uma barbearia de demonstração. "
    "Responda sempre em inglês, em poucas frases, com tom cordial e profissional. "
) * 300 + f" Execução de teste: {uuid.uuid4()}."  # bem acima do mínimo cacheável (4096 tokens).


def _skip_without_credentials() -> tuple[str, str]:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    model = os.environ.get("ANTHROPIC_MODEL")
    if not api_key or not model:
        pytest.skip("ANTHROPIC_API_KEY/ANTHROPIC_MODEL não configurados neste ambiente")
    return api_key, model


@pytest.mark.live
def test_live_call_returns_response_and_shows_cache_created_then_read(
    caplog: pytest.LogCaptureFixture,
) -> None:
    api_key, model = _skip_without_credentials()
    adapter = AnthropicLlmClient(api_key=api_key, model=model)
    messages = (LlmMessage(role="user", content="What are your opening hours?"),)

    with caplog.at_level("INFO", logger="barber_demo.infrastructure.anthropic.client"):
        first = adapter.complete(messages, (), system=_STABLE_SYSTEM_PREFIX)
        second = adapter.complete(messages, (), system=_STABLE_SYSTEM_PREFIX)

    assert first.text
    assert second.text

    usage_logs = [
        record.__dict__["fields"] for record in caplog.records if record.message == "llm.usage"
    ]
    assert len(usage_logs) == 2
    first_usage, second_usage = usage_logs
    assert first_usage["cache_creation_input_tokens"] > 0, (
        "1ª chamada deveria criar cache (prefixo bem acima do mínimo cacheável)"
    )
    assert second_usage["cache_read_input_tokens"] > 0, (
        "2ª chamada deveria ler o cache criado pela 1ª (mesmo prefixo estável)"
    )
