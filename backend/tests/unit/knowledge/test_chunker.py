import pytest

from barber_demo.domain.knowledge import ChunkingError, chunk_markdown


def test_splits_by_heading() -> None:
    text = "# Title\n\nIntro text.\n\n## Hours\n\nOpen 9 to 5.\n\n## Pricing\n\nHaircut $25.\n"

    chunks = chunk_markdown(text, source="doc")

    assert [c.heading for c in chunks] == ["Title", "Hours", "Pricing"]
    assert [c.text for c in chunks] == ["Intro text.", "Open 9 to 5.", "Haircut $25."]


def test_chunk_ids_are_sequential_and_stable() -> None:
    text = "## A\n\nfirst\n\n## B\n\nsecond\n"

    chunks = chunk_markdown(text, source="barber-house")

    assert [c.id for c in chunks] == ["barber-house-1", "barber-house-2"]


def test_strips_front_matter_before_chunking() -> None:
    text = '---\ntitle: "Doc"\nsource: doc\n---\n\n## Hours\n\nOpen 9 to 5.\n'

    chunks = chunk_markdown(text, source="doc")

    assert len(chunks) == 1
    assert "title:" not in chunks[0].text
    assert chunks[0].text == "Open 9 to 5."


def test_same_input_always_produces_the_same_chunks() -> None:
    text = (
        "## Hours\n\n" + ("Lorem ipsum dolor sit amet. " * 80) + "\n\n## Pricing\n\nHaircut $25.\n"
    )

    runs = [chunk_markdown(text, source="doc", max_chars=200, overlap=40) for _ in range(3)]

    assert runs[0] == runs[1] == runs[2]
    assert len(runs[0]) > 1


def test_no_chunk_exceeds_max_chars() -> None:
    text = "## Hours\n\n" + ("word " * 500) + "\n"

    chunks = chunk_markdown(text, source="doc", max_chars=300, overlap=50)

    assert all(len(c.text) <= 300 for c in chunks)
    assert len(chunks) > 1


def test_long_section_overlaps_between_consecutive_chunks() -> None:
    text = "## Hours\n\n" + ("abcdefghij " * 60) + "\n"

    chunks = chunk_markdown(text, source="doc", max_chars=200, overlap=50)

    assert len(chunks) > 1
    # O fim do primeiro trecho reaparece no início do segundo (sobreposição real).
    tail = chunks[0].text[-30:].strip()
    assert tail in chunks[1].text


def test_no_heading_is_lost_across_multiple_chunks_of_the_same_section() -> None:
    text = "## Hours\n\n" + ("word " * 500) + "\n\n## Pricing\n\nHaircut $25.\n"

    chunks = chunk_markdown(text, source="doc", max_chars=300, overlap=50)

    headings = {c.heading for c in chunks}
    assert headings == {"Hours", "Pricing"}
    assert all(c.heading == "Pricing" for c in chunks if c.text == "Haircut $25.")


def test_does_not_cut_mid_word() -> None:
    text = "## Hours\n\n" + ("abcdefghij " * 60) + "\n"

    chunks = chunk_markdown(text, source="doc", max_chars=53, overlap=10)

    for chunk in chunks:
        assert not chunk.text.startswith(" ")
        for word in chunk.text.split():
            assert word == "abcdefghij" or word.strip(".,") == "abcdefghij"


def test_heading_without_body_still_produces_a_chunk() -> None:
    text = "## Staff\n\n## Pricing\n\nHaircut $25.\n"

    chunks = chunk_markdown(text, source="doc")

    assert [c.heading for c in chunks] == ["Staff", "Pricing"]
    assert chunks[0].text == "Staff"
    assert chunks[1].text == "Haircut $25."


def test_trailing_heading_without_body_still_produces_a_chunk() -> None:
    text = "## Pricing\n\nHaircut $25.\n\n## Staff\n"

    chunks = chunk_markdown(text, source="doc")

    assert [c.heading for c in chunks] == ["Pricing", "Staff"]
    assert chunks[1].text == "Staff"


def test_empty_document_raises() -> None:
    with pytest.raises(ChunkingError):
        chunk_markdown("   \n\n", source="doc")


def test_blank_source_raises() -> None:
    with pytest.raises(ChunkingError):
        chunk_markdown("## Hours\n\nOpen.\n", source="  ")


@pytest.mark.parametrize("max_chars,overlap", [(0, 0), (-10, 0), (100, 100), (100, 150)])
def test_invalid_size_parameters_raise(max_chars: int, overlap: int) -> None:
    with pytest.raises(ChunkingError):
        chunk_markdown("## Hours\n\nOpen.\n", source="doc", max_chars=max_chars, overlap=overlap)
