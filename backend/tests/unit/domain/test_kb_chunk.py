import math

import pytest

from barber_demo.domain import (
    InvalidKbChunkError,
    InvalidRetrievalResultError,
    KbChunk,
    RetrievalResult,
)


def test_valid_chunk_without_embedding_yet() -> None:
    chunk = KbChunk(id="chunk-1", source="horario.md", text="Aberto das 9h às 19h.")
    assert chunk.embedding is None


def test_valid_chunk_with_embedding() -> None:
    chunk = KbChunk(
        id="chunk-1", source="horario.md", text="Aberto das 9h às 19h.", embedding=(0.1, 0.2)
    )
    assert chunk.embedding == (0.1, 0.2)


def test_heading_defaults_to_empty_string() -> None:
    chunk = KbChunk(id="chunk-1", source="horario.md", text="Aberto das 9h às 19h.")
    assert chunk.heading == ""


def test_heading_is_kept_verbatim() -> None:
    chunk = KbChunk(
        id="chunk-1", source="horario.md", text="Aberto das 9h às 19h.", heading="Hours"
    )
    assert chunk.heading == "Hours"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"id": "", "source": "horario.md", "text": "Aberto das 9h às 19h."},
        {"id": "chunk-1", "source": "", "text": "Aberto das 9h às 19h."},
        {"id": "chunk-1", "source": "horario.md", "text": "   "},
        {"id": "chunk-1", "source": "horario.md", "text": "Aberto.", "embedding": ()},
        {"id": "chunk-1", "source": "horario.md", "text": "Aberto.", "embedding": "0.1,0.2"},
        {"id": "chunk-1", "source": "horario.md", "text": "Aberto.", "embedding": (0.1, "x")},
        {"id": "chunk-1", "source": "horario.md", "text": "Aberto.", "embedding": (0.1, True)},
        {"id": "chunk-1", "source": "horario.md", "text": "Aberto.", "embedding": (0.1, math.nan)},
        {"id": "chunk-1", "source": "horario.md", "text": "Aberto.", "embedding": (0.1, math.inf)},
    ],
)
def test_invalid_chunk_raises(kwargs: dict[str, object]) -> None:
    with pytest.raises(InvalidKbChunkError):
        KbChunk(**kwargs)  # type: ignore[arg-type]


def test_retrieval_result_wraps_chunk_and_score() -> None:
    chunk = KbChunk(id="chunk-1", source="horario.md", text="Aberto das 9h às 19h.")
    result = RetrievalResult(chunk=chunk, score=0.87)
    assert result.chunk is chunk
    assert result.score == pytest.approx(0.87)


@pytest.mark.parametrize("score", [math.nan, math.inf, -math.inf, True, "0.9"])
def test_retrieval_result_rejects_invalid_score(score: object) -> None:
    chunk = KbChunk(id="chunk-1", source="horario.md", text="Aberto das 9h às 19h.")
    with pytest.raises(InvalidRetrievalResultError):
        RetrievalResult(chunk=chunk, score=score)  # type: ignore[arg-type]
