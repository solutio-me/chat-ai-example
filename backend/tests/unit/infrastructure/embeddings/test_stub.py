"""Testes do fake `StubEmbeddingModel`: sem ONNX, sem rede — roda sempre, inclusive
sem `make models`. É o `EmbeddingModel` rápido para o resto da suíte.
"""

from __future__ import annotations

import math

from barber_demo.application.ports import EmbeddingModel
from barber_demo.infrastructure.embeddings.constants import EMBEDDING_DIMENSION
from barber_demo.infrastructure.embeddings.stub import StubEmbeddingModel


def test_satisfies_embedding_model_port() -> None:
    assert isinstance(StubEmbeddingModel(), EmbeddingModel)


def test_vector_has_expected_dimension_and_is_normalized() -> None:
    assert EMBEDDING_DIMENSION == 384
    vector = StubEmbeddingModel().embed("How much is a haircut?")
    assert len(vector) == EMBEDDING_DIMENSION
    norm = math.sqrt(sum(value * value for value in vector))
    assert math.isclose(norm, 1.0, abs_tol=1e-9)


def test_same_text_always_yields_the_same_vector() -> None:
    model = StubEmbeddingModel()
    first = model.embed("Do you take walk-ins?")
    second = model.embed("Do you take walk-ins?")
    third = StubEmbeddingModel().embed("Do you take walk-ins?")  # outra instância
    assert list(first) == list(second) == list(third)


def test_different_texts_yield_different_vectors() -> None:
    model = StubEmbeddingModel()
    a = model.embed("How much is a haircut?")
    b = model.embed("What are your opening hours?")
    assert list(a) != list(b)


def test_batch_preserves_input_order() -> None:
    model = StubEmbeddingModel()
    texts = ["How much is a haircut?", "What are your opening hours?", "Do you take walk-ins?"]
    batch = model.embed_many(texts)
    individually = [model.embed(text) for text in texts]
    assert [list(vector) for vector in batch] == [list(vector) for vector in individually]


def test_embed_many_empty_list_returns_empty() -> None:
    assert list(StubEmbeddingModel().embed_many([])) == []
