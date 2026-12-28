"""CLI de inspeção do retrieval: `make ask-kb Q="..."`.

Mostra os `top_k` trechos mais similares à pergunta, a pontuação de cada um e a
decisão final (responde com contexto / recusa por falta de contexto acima do
threshold) — sem passar por nenhum LLM, só `EmbeddingModel` (R2) +
`PostgresKnowledgeRepository`/`KnowledgeRetriever` (R3). É a ferramenta usada para
calibrar `DEFAULT_TOP_K`/`DEFAULT_SIMILARITY_THRESHOLD`
(`application/knowledge/retriever.py`) contra `backend/kb/retrieval_questions.yaml` —
ver o docstring de `knowledge_ingest.py`, seção "Calibração".

Uso como script: `uv run python -m barber_demo.infrastructure.postgres.knowledge_ask "pergunta"`.
"""

from __future__ import annotations

import sys

from barber_demo.application.knowledge.privacy_guard import is_third_party_schedule_request
from barber_demo.application.knowledge.retriever import (
    DEFAULT_SIMILARITY_THRESHOLD,
    DEFAULT_TOP_K,
)
from barber_demo.infrastructure.config import Settings, SettingsError
from barber_demo.infrastructure.embeddings.fastembed_adapter import FastEmbedAdapter
from barber_demo.infrastructure.logging import configure_logging
from barber_demo.infrastructure.postgres.connection import build_pool
from barber_demo.infrastructure.postgres.knowledge_repository import PostgresKnowledgeRepository

# Mesmo espírito do limite de mensagem do contrato `/chat` (413 message_too_long,
# `docs/api-contract.md`): esta CLI não tem esse limite por padrão porque não passa
# pelo endpoint HTTP, mas uma pergunta absurdamente longa ainda assim não ajuda a
# calibrar o retrieval (embedding de um texto gigante, sem valor de diagnóstico) e
# pode mascarar erro de uso (colar o arquivo inteiro em vez de uma pergunta).
_MAX_QUERY_CHARS = 500


def main(argv: list[str] | None = None) -> None:
    configure_logging()
    args = argv if argv is not None else sys.argv[1:]
    if not args or not args[0].strip():
        raise SystemExit('Uso: make ask-kb Q="sua pergunta"')
    query = args[0]
    if len(query) > _MAX_QUERY_CHARS:
        raise SystemExit(
            f"Pergunta longa demais ({len(query)} caracteres, limite {_MAX_QUERY_CHARS})."
        )

    try:
        settings = Settings.from_env()
    except SettingsError as exc:
        raise SystemExit(str(exc)) from exc
    if settings.database_url is None:
        raise SystemExit("DATABASE_URL não definida no ambiente (.env).")

    pool = build_pool(settings.database_url, min_size=1, max_size=2)
    try:
        repository = PostgresKnowledgeRepository(pool)
        embedding_model = FastEmbedAdapter()
        embedding = embedding_model.embed(query)
        candidates = repository.search_by_embedding(embedding, top_k=DEFAULT_TOP_K)
    finally:
        pool.close()

    accepted = [c for c in candidates if c.score >= DEFAULT_SIMILARITY_THRESHOLD]

    print(f'Pergunta: "{query}"')
    print(f"top_k={DEFAULT_TOP_K}  threshold={DEFAULT_SIMILARITY_THRESHOLD}")
    print()
    if not candidates:
        print("(nenhum trecho na base de conhecimento)")
    for candidate in candidates:
        above = candidate.score >= DEFAULT_SIMILARITY_THRESHOLD
        mark = "✓ acima do threshold" if above else "  abaixo do threshold"
        print(
            f"  score={candidate.score:.4f} {mark}  "
            f"chunk_id={candidate.chunk.id}  heading={candidate.chunk.heading!r}  "
            f"source={candidate.chunk.source!r}"
        )
        print(f"    {candidate.chunk.text[:160]}{'…' if len(candidate.chunk.text) > 160 else ''}")
    print()
    if accepted:
        print(f"Decisão: RESPONDE com contexto ({len(accepted)} trecho(s) acima do threshold).")
    else:
        print("Decisão: RECUSA (nenhum trecho acima do threshold) — sem resposta ancorada na base.")

    # R3b (#30): esta CLI chama `search_by_embedding` direto, sem passar pelo
    # `KnowledgeRetriever` (propositalmente — é isso que permite inspecionar o score
    # bruto para calibração). Isso esconde a regra de recusa de privacidade
    # (`privacy_guard.is_third_party_schedule_request`), que roda ANTES do embedding no
    # retriever real e barra a consulta independente do que os candidatos acima mostram.
    # Sem este aviso, quem rodar `make ask-kb` com uma pergunta da família do eval 9
    # veria "RESPONDE com contexto" mesmo quando o agente de verdade recusa.
    if is_third_party_schedule_request(query):
        print()
        print(
            "Aviso: o KnowledgeRetriever real recusa esta pergunta ANTES do embedding "
            "(regra de privacidade determinística para pedidos sobre agendamento de "
            "outra pessoa — ver application/knowledge/privacy_guard.py). Os candidatos "
            "acima são só o score bruto do repositório, para calibração; não refletem "
            "a decisão final do agente para esta pergunta."
        )


if __name__ == "__main__":
    main()
