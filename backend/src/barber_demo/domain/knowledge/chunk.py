"""Saída crua do chunker: um trecho de um documento Markdown da base de conhecimento."""

from __future__ import annotations

from dataclasses import dataclass

from barber_demo.domain.knowledge.exceptions import InvalidKnowledgeChunkError


@dataclass(frozen=True, slots=True)
class KnowledgeChunk:
    """Um trecho extraído de um documento fonte, antes de virar embedding.

    Diferente de `KbChunk` (que já carrega o vetor de embedding, preenchido por R2),
    `KnowledgeChunk` é a saída pura do chunker: só texto e metadados de proveniência
    (`heading`, `source`). Quem gerar embeddings decide como mapear cada
    `KnowledgeChunk` para um `KbChunk`.
    """

    id: str
    source: str
    heading: str
    text: str

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise InvalidKnowledgeChunkError("KnowledgeChunk.id não pode ser vazio")
        if not self.source.strip():
            raise InvalidKnowledgeChunkError("KnowledgeChunk.source não pode ser vazio")
        if not self.heading.strip():
            raise InvalidKnowledgeChunkError("KnowledgeChunk.heading não pode ser vazio")
        if not self.text.strip():
            raise InvalidKnowledgeChunkError("KnowledgeChunk.text não pode ser vazio")
