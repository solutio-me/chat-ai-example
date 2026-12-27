"""Testes de `ingest()` com fakes: sem Postgres, sem fastembed (`StubEmbeddingModel`).

A integração com o Postgres de verdade (upsert/remoção de órfãos) já é coberta por
`tests/integration/postgres/test_knowledge_repository.py` (`replace_all`); aqui o que
importa é que `ingest()` lê os `.md` certos, chunka e repassa para o repositório.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from barber_demo.domain.kb_chunk import KbChunk
from barber_demo.infrastructure.embeddings.stub import StubEmbeddingModel
from barber_demo.infrastructure.postgres.knowledge_ingest import ingest, load_kb_markdown_files


class _RecordingRepository:
    def __init__(self) -> None:
        self.received: Sequence[KbChunk] | None = None

    def replace_all(self, chunks: Sequence[KbChunk]) -> tuple[int, int]:
        self.received = list(chunks)
        return len(chunks), 0


def _write_md(tmp_path: Path, name: str, body: str) -> None:
    (tmp_path / name).write_text(body, encoding="utf-8")


def test_load_kb_markdown_files_is_sorted(tmp_path: Path) -> None:
    _write_md(tmp_path, "b.md", "# B\n\nconteúdo b")
    _write_md(tmp_path, "a.md", "# A\n\nconteúdo a")

    files = load_kb_markdown_files(tmp_path)

    assert [f.name for f in files] == ["a.md", "b.md"]


def test_ingest_raises_when_kb_dir_has_no_markdown(tmp_path: Path) -> None:
    repository = _RecordingRepository()
    with pytest.raises(ValueError, match="nenhum .md"):
        ingest(repository, StubEmbeddingModel(), tmp_path)


def test_ingest_chunks_embeds_and_forwards_to_replace_all(tmp_path: Path) -> None:
    _write_md(
        tmp_path,
        "shop.md",
        "## Hours\n\nOpen 9am-7pm.\n\n## Pricing\n\nHaircut $25.\n",
    )
    repository = _RecordingRepository()

    upserted, deleted = ingest(repository, StubEmbeddingModel(), tmp_path)

    assert (upserted, deleted) == (2, 0)
    assert repository.received is not None
    headings = [chunk.heading for chunk in repository.received]
    sources = {chunk.source for chunk in repository.received}
    assert headings == ["Hours", "Pricing"]
    assert sources == {"shop"}
    assert all(chunk.embedding is not None for chunk in repository.received)


def test_ingest_treats_every_md_file_as_one_batch(tmp_path: Path) -> None:
    _write_md(tmp_path, "a.md", "## Section A\n\nConteúdo A.\n")
    _write_md(tmp_path, "b.md", "## Section B\n\nConteúdo B.\n")
    repository = _RecordingRepository()

    ingest(repository, StubEmbeddingModel(), tmp_path)

    assert repository.received is not None
    assert len(repository.received) == 2
    assert {chunk.source for chunk in repository.received} == {"a", "b"}
