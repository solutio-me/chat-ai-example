import pytest

from barber_demo.domain.knowledge import InvalidKnowledgeChunkError, KnowledgeChunk


def test_valid_chunk() -> None:
    chunk = KnowledgeChunk(id="barber-house-1", source="barber-house", heading="Hours", text="...")
    assert chunk.id == "barber-house-1"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"id": "", "source": "barber-house", "heading": "Hours", "text": "x"},
        {"id": "barber-house-1", "source": "   ", "heading": "Hours", "text": "x"},
        {"id": "barber-house-1", "source": "barber-house", "heading": "", "text": "x"},
        {"id": "barber-house-1", "source": "barber-house", "heading": "Hours", "text": "  "},
    ],
)
def test_invalid_chunk_raises(kwargs: dict[str, str]) -> None:
    with pytest.raises(InvalidKnowledgeChunkError):
        KnowledgeChunk(**kwargs)
