"""Testes de `KnowledgeRetriever` com fakes — sem Postgres, sem modelo real.

A lógica testada aqui (embedar, pedir top_k ao repositório, filtrar por threshold,
preservar ordem) é toda do `KnowledgeRetriever`; a implementação real do
`KnowledgeRepository` (Postgres, R3) tem sua própria suíte de integração
(`tests/integration/postgres/test_knowledge_repository.py`).
"""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from barber_demo.application.knowledge.retriever import KnowledgeRetriever
from barber_demo.application.ports import EmbeddingModel, KnowledgeRepository
from barber_demo.domain.kb_chunk import KbChunk
from barber_demo.domain.retrieval_result import RetrievalResult


class _FakeEmbeddingModel:
    def __init__(self) -> None:
        self.embed_calls: list[str] = []

    def embed(self, text: str) -> Sequence[float]:
        self.embed_calls.append(text)
        return [float(len(text))]

    def embed_many(self, texts: Sequence[str]) -> Sequence[Sequence[float]]:
        return [self.embed(text) for text in texts]


class _FakeKnowledgeRepository:
    """Devolve resultados fixos, só registrando o `top_k` pedido."""

    def __init__(self, results: Sequence[RetrievalResult]) -> None:
        self._results = results
        self.requested_top_k: int | None = None

    def add_chunk(self, chunk: KbChunk) -> None:
        raise NotImplementedError

    def search_by_embedding(
        self, embedding: Sequence[float], top_k: int
    ) -> Sequence[RetrievalResult]:
        self.requested_top_k = top_k
        return self._results[:top_k]


def _result(chunk_id: str, score: float, heading: str = "Hours") -> RetrievalResult:
    chunk = KbChunk(id=chunk_id, source="barber-house", heading=heading, text="texto qualquer")
    return RetrievalResult(chunk=chunk, score=score)


def test_satisfies_retriever_port() -> None:
    from barber_demo.application.ports import Retriever

    retriever = KnowledgeRetriever(_FakeEmbeddingModel(), _FakeKnowledgeRepository(()))
    assert isinstance(retriever, Retriever)


def test_forwards_top_k_to_repository() -> None:
    repository = _FakeKnowledgeRepository((_result("c1", 0.9),))
    retriever = KnowledgeRetriever(_FakeEmbeddingModel(), repository)

    retriever.retrieve("pergunta", top_k=5)

    assert repository.requested_top_k == 5


def test_filters_out_results_below_threshold_preserving_order() -> None:
    repository = _FakeKnowledgeRepository(
        (_result("c1", 0.90), _result("c2", 0.70), _result("c3", 0.40))
    )
    retriever = KnowledgeRetriever(_FakeEmbeddingModel(), repository, similarity_threshold=0.6)

    results = retriever.retrieve("pergunta", top_k=3)

    assert [r.chunk.id for r in results] == ["c1", "c2"]


def test_empty_when_nothing_clears_the_threshold() -> None:
    repository = _FakeKnowledgeRepository((_result("c1", 0.40), _result("c2", 0.30)))
    retriever = KnowledgeRetriever(_FakeEmbeddingModel(), repository, similarity_threshold=0.6)

    results = retriever.retrieve("pergunta")

    assert results == []


def test_empty_repository_is_a_refusal_not_an_error() -> None:
    retriever = KnowledgeRetriever(_FakeEmbeddingModel(), _FakeKnowledgeRepository(()))

    assert retriever.retrieve("qualquer coisa") == []


@pytest.mark.parametrize("embedding_model", [_FakeEmbeddingModel()])
def test_accepts_any_embedding_model_duck_typed(embedding_model: EmbeddingModel) -> None:
    assert isinstance(embedding_model, EmbeddingModel)


def test_accepts_any_knowledge_repository_duck_typed() -> None:
    assert isinstance(_FakeKnowledgeRepository(()), KnowledgeRepository)


def test_blocks_third_party_schedule_requests_before_touching_embedding_or_repository() -> None:
    # R3b (#30): pedido sobre agendamento de outra pessoa nunca deve custar um
    # embedding nem uma ida ao repositório — a recusa é decidida antes, por
    # `is_third_party_schedule_request` (ver privacy_guard.py).
    embedding_model = _FakeEmbeddingModel()
    repository = _FakeKnowledgeRepository((_result("c1", 0.95, heading="Payment"),))
    retriever = KnowledgeRetriever(embedding_model, repository)

    results = retriever.retrieve("What time is Jamie's appointment?")

    assert results == []
    assert embedding_model.embed_calls == []
    assert repository.requested_top_k is None
