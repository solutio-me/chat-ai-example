"""Testes de integração de `PostgresKnowledgeRepository` contra um Postgres real.

Usa `StubEmbeddingModel` (determinístico, sem fastembed/rede) para os vetores — a
qualidade semântica do modelo real já foi calibrada manualmente contra
`backend/kb/retrieval_questions.yaml` (ver docstring de `knowledge_ingest.py`); o que
este arquivo prova é o comportamento do adaptador Postgres em si: upsert idempotente
por `content_hash`, remoção de órfãos, ordenação por similaridade com desempate
determinístico.
"""

from __future__ import annotations

import pytest
from psycopg_pool import ConnectionPool

from barber_demo.domain.kb_chunk import KbChunk
from barber_demo.infrastructure.embeddings.stub import StubEmbeddingModel
from barber_demo.infrastructure.postgres.knowledge_repository import (
    PostgresKnowledgeRepository,
    content_hash,
)

pytestmark = pytest.mark.integration

_MODEL = StubEmbeddingModel()


def _chunk(
    chunk_id: str, text: str, heading: str = "Hours", source: str = "barber-house"
) -> KbChunk:
    return KbChunk(
        id=chunk_id, source=source, heading=heading, text=text, embedding=_MODEL.embed(text)
    )


def _count(db_pool: ConnectionPool) -> int:
    with db_pool.connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM kb_chunks")
        row = cur.fetchone()
        assert row is not None
        return int(row[0])


def test_add_chunk_then_search_returns_it_with_metadata(db_pool: ConnectionPool) -> None:
    repository = PostgresKnowledgeRepository(db_pool)
    chunk = _chunk("c1", "Sunday: Closed.", heading="Hours")
    repository.add_chunk(chunk)

    results = repository.search_by_embedding(_MODEL.embed("Sunday: Closed."), top_k=1)

    assert len(results) == 1
    assert results[0].chunk.id == "c1"
    assert results[0].chunk.heading == "Hours"
    assert results[0].chunk.source == "barber-house"
    assert results[0].score == pytest.approx(1.0, abs=1e-6)


def test_add_chunk_twice_with_same_text_does_not_duplicate(db_pool: ConnectionPool) -> None:
    repository = PostgresKnowledgeRepository(db_pool)
    repository.add_chunk(_chunk("c1", "Haircut - $25."))
    repository.add_chunk(_chunk("c1", "Haircut - $25."))

    assert _count(db_pool) == 1


def test_add_chunk_upserts_metadata_when_text_is_the_same(db_pool: ConnectionPool) -> None:
    repository = PostgresKnowledgeRepository(db_pool)
    repository.add_chunk(_chunk("c1", "Haircut - $25.", heading="Old Heading"))
    repository.add_chunk(_chunk("c1-renumbered", "Haircut - $25.", heading="Services & Pricing"))

    results = repository.search_by_embedding(_MODEL.embed("Haircut - $25."), top_k=1)

    assert _count(db_pool) == 1
    assert results[0].chunk.id == "c1-renumbered"
    assert results[0].chunk.heading == "Services & Pricing"


def test_search_by_embedding_orders_by_similarity_descending(db_pool: ConnectionPool) -> None:
    repository = PostgresKnowledgeRepository(db_pool)
    repository.add_chunk(_chunk("close", "Are you open on Sunday?"))
    repository.add_chunk(_chunk("far", "Totally unrelated text about something else."))

    results = repository.search_by_embedding(_MODEL.embed("Are you open on Sunday?"), top_k=2)

    assert [r.chunk.id for r in results] == ["close", "far"]
    assert results[0].score > results[1].score


def test_search_by_embedding_is_deterministic_across_repeated_calls(
    db_pool: ConnectionPool,
) -> None:
    repository = PostgresKnowledgeRepository(db_pool)
    repository.add_chunk(_chunk("a", "Haircut - $25."))
    repository.add_chunk(_chunk("b", "Beard trim - $15."))
    repository.add_chunk(_chunk("c", "Haircut + beard trim - $35."))
    query = _MODEL.embed("How much is a beard trim?")

    runs = [
        [(r.chunk.id, r.score) for r in repository.search_by_embedding(query, top_k=3)]
        for _ in range(3)
    ]

    assert runs[0] == runs[1] == runs[2]


def test_search_by_embedding_rejects_non_positive_top_k(db_pool: ConnectionPool) -> None:
    repository = PostgresKnowledgeRepository(db_pool)
    with pytest.raises(ValueError, match="top_k"):
        repository.search_by_embedding(_MODEL.embed("qualquer coisa"), top_k=0)


def test_replace_all_upserts_and_removes_orphans(db_pool: ConnectionPool) -> None:
    repository = PostgresKnowledgeRepository(db_pool)
    repository.add_chunk(_chunk("stale", "This section no longer exists in the source."))

    upserted, deleted = repository.replace_all(
        [_chunk("fresh-1", "Hours text."), _chunk("fresh-2", "Pricing text.")]
    )

    assert upserted == 2
    assert deleted == 1
    assert _count(db_pool) == 2
    remaining_ids = {
        r.chunk.id
        for r in repository.search_by_embedding(_MODEL.embed("Hours text."), top_k=10)
    }
    assert remaining_ids == {"fresh-1", "fresh-2"}


def test_replace_all_called_twice_with_same_chunks_is_idempotent(db_pool: ConnectionPool) -> None:
    repository = PostgresKnowledgeRepository(db_pool)
    chunks = [_chunk("a", "Hours text."), _chunk("b", "Pricing text.")]

    repository.replace_all(chunks)
    upserted, deleted = repository.replace_all(chunks)

    assert upserted == 2
    assert deleted == 0
    assert _count(db_pool) == 2


def test_replace_all_with_empty_list_raises_and_does_not_touch_the_base(
    db_pool: ConnectionPool,
) -> None:
    repository = PostgresKnowledgeRepository(db_pool)
    repository.add_chunk(_chunk("a", "Hours text."))
    repository.add_chunk(_chunk("b", "Pricing text."))

    with pytest.raises(ValueError, match="vazia"):
        repository.replace_all([])

    assert _count(db_pool) == 2
    remaining_ids = {
        r.chunk.id for r in repository.search_by_embedding(_MODEL.embed("Hours text."), top_k=10)
    }
    assert remaining_ids == {"a", "b"}


def test_content_hash_is_the_same_for_the_same_text() -> None:
    assert content_hash("Haircut - $25.") == content_hash("Haircut - $25.")
    assert content_hash("Haircut - $25.") != content_hash("Beard trim - $15.")
