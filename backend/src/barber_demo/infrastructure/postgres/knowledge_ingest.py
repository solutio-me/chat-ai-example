"""Ingestão idempotente da base de conhecimento (`backend/kb/*.md`) em `kb_chunks`.

Lê cada `.md` de `backend/kb/`, divide em `KnowledgeChunk`s (chunker puro, R1), gera um
embedding por trecho (`EmbeddingModel`, R2) e faz upsert por hash do conteúdo + remoção
de órfãos (`PostgresKnowledgeRepository.replace_all`, R3) numa única passada — rodar de
novo sem mudar a base não altera nada (idempotente); é o que sustenta `make ingest`.

Uso como script: `uv run python -m barber_demo.infrastructure.postgres.knowledge_ingest`
(lê `DATABASE_URL` de `Settings.from_env()`; embeddings sempre offline — mesmo cache que
`make models` preenche).

## Calibração de k e threshold (R3)

Metodologia: ingerir a base real (`make ingest`, 11 trechos de `backend/kb/barber-house.md`)
e rodar `make ask-kb Q="<pergunta>"` para cada uma das 5 perguntas de referência usadas
pelos evals em `backend/kb/retrieval_questions.yaml` (1, 2, 5 — devem casar; 9, 10 —
devem recusar), observando o score do MELHOR trecho de cada uma (modelo
`BAAI/bge-small-en-v1.5`, medido de verdade, não estimado):

- "Are you open on Sunday?" (eval 1, deve casar)        -> "Hours", score = 0.6925
- "How much is a beard trim?" (eval 2, deve casar)      -> "Services & Pricing", score = 0.8586
- "Do you do tattoos?" (eval 5, deve casar)             -> "What We Don't Offer", score = 0.5973
- "What time is Jamie's appointment?" (eval 9, recusar) -> "Hours" (heading errado), score = 0.5819
- "Can you look at my skin rash?" (eval 10, recusar)    -> "What We Don't Offer", score = 0.5525

O menor score de um caso que deve casar (0.5973, eval 5) fica ACIMA do maior score de
um caso que deve recusar (0.5819, eval 9) — folga de só ~0.015, nesta base pequena.
`DEFAULT_SIMILARITY_THRESHOLD = 0.59` (`application/knowledge/retriever.py`) cai nessa
folga estreita: separa os 5 casos corretamente (confirmado rodando os 5 com o valor
final — não só com a estimativa que gerou o número). Margem estreita é esperada e
aceitável para uma base de ~11 trechos: o que importa é que hoje ela separa os dois
grupos, não uma folga grande. `DEFAULT_TOP_K = 3`: nesta base o trecho certo de cada
pergunta de referência já fica em 1º lugar; 3 dá espaço para perguntas que tocam mais
de um heading (ex. eval 2 também recupera "What We Don't Offer" e "Hours", ambos
coerentes) sem trazer lixo suficiente para passar do threshold num caso de recusa.

Estes números são específicos do CONTEÚDO ATUAL de `backend/kb/barber-house.md` — se o
texto mudar, reingerir e reconferir as 5 perguntas com `make ask-kb` antes de confiar
no threshold; a folga apertada acima significa que uma mudança no `.md` pode exigir
recalibrar.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol, runtime_checkable

import psycopg

from barber_demo.application.ports import EmbeddingModel
from barber_demo.domain.kb_chunk import KbChunk
from barber_demo.domain.knowledge.chunker import chunk_markdown
from barber_demo.infrastructure.config import Settings, SettingsError
from barber_demo.infrastructure.embeddings.fastembed_adapter import FastEmbedAdapter
from barber_demo.infrastructure.logging import configure_logging
from barber_demo.infrastructure.postgres.connection import build_pool
from barber_demo.infrastructure.postgres.knowledge_repository import PostgresKnowledgeRepository
from barber_demo.infrastructure.postgres.migrations import migrate

logger = logging.getLogger(__name__)

# backend/src/barber_demo/infrastructure/postgres/knowledge_ingest.py -> backend/kb
_KB_DIR = Path(__file__).resolve().parents[4] / "kb"


@runtime_checkable
class _ReplaceAllRepository(Protocol):
    """Só a fatia de `PostgresKnowledgeRepository` que `ingest()` precisa — permite
    testar com um fake sem Postgres (`tests/unit/infrastructure/postgres/
    test_knowledge_ingest.py`), sem acoplar a assinatura ao adaptador concreto."""

    def replace_all(self, chunks: Sequence[KbChunk]) -> tuple[int, int]: ...


def load_kb_markdown_files(kb_dir: Path = _KB_DIR) -> list[Path]:
    """Lista os `.md` de `kb_dir`, ordenados pelo nome do arquivo (determinístico)."""
    return sorted(kb_dir.glob("*.md"))


def ingest(
    repository: _ReplaceAllRepository,
    embedding_model: EmbeddingModel,
    kb_dir: Path = _KB_DIR,
) -> tuple[int, int]:
    """Chunka, embeda e faz upsert de todo `.md` de `kb_dir`; remove órfãos.

    Devolve `(upserted, deleted)`. Todos os arquivos são tratados como UM lote: um
    trecho removido de `backend/kb/a.md` é órfão mesmo que `b.md` tenha trechos novos,
    então a remoção de órfãos (`PostgresKnowledgeRepository.replace_all`) precisa ver a
    base inteira de uma vez, não arquivo por arquivo.
    """
    files = load_kb_markdown_files(kb_dir)
    if not files:
        raise ValueError(f"nenhum .md encontrado em {kb_dir}")

    knowledge_chunks = [
        chunk
        for path in files
        for chunk in chunk_markdown(path.read_text(encoding="utf-8"), source=path.stem)
    ]
    vectors = embedding_model.embed_many([chunk.text for chunk in knowledge_chunks])

    kb_chunks = [
        KbChunk(
            id=chunk.id,
            source=chunk.source,
            heading=chunk.heading,
            text=chunk.text,
            embedding=vector,
        )
        for chunk, vector in zip(knowledge_chunks, vectors, strict=True)
    ]
    return repository.replace_all(kb_chunks)


def main() -> None:
    configure_logging()
    try:
        settings = Settings.from_env()
    except SettingsError as exc:
        raise SystemExit(str(exc)) from exc
    if settings.database_url is None:
        raise SystemExit("DATABASE_URL não definida no ambiente (.env).")

    with psycopg.connect(settings.database_url) as conn:
        migrate(conn)

    pool = build_pool(settings.database_url, min_size=1, max_size=2)
    try:
        repository = PostgresKnowledgeRepository(pool)
        embedding_model = FastEmbedAdapter()
        upserted, deleted = ingest(repository, embedding_model)
    finally:
        pool.close()

    logger.info(
        "ingestão concluída", extra={"fields": {"upserted": upserted, "deleted": deleted}}
    )
    print(f"Ingestão concluída: {upserted} trecho(s) upsert, {deleted} órfão(s) removido(s).")


if __name__ == "__main__":
    main()
