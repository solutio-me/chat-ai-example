"""Pedaço de texto da base de conhecimento fictícia, pronto para embedding e busca."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from barber_demo.domain.exceptions import InvalidKbChunkError


@dataclass(frozen=True, slots=True)
class KbChunk:
    """Um trecho da base de conhecimento (horário, preços, políticas) usado no RAG.

    `embedding` é `None` até o adaptador de embeddings (R2) preenchê-lo. O domínio não
    sabe gerar embeddings nem conhece a dimensão esperada por um modelo em particular
    (isso varia por modelo e é decisão do R2/R3); valida só a forma que todo vetor de
    embedding precisa ter para fazer sentido: não vazio e só números finitos.
    """

    id: str
    source: str
    text: str
    # Acrescentado pelo R3: o heading do Markdown fonte (`KnowledgeChunk.heading`, R1),
    # para o `Retriever` devolver de onde o trecho veio (critério de aceite do R3).
    # Opcional (default "") para não quebrar quem já construía `KbChunk` sem heading
    # (ex.: `tests/unit/agent/test_agent_service.py`, do G1) — nunca validado como
    # obrigatório, ao contrário de `id`/`source`/`text`.
    heading: str = ""
    embedding: Sequence[float] | None = None

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise InvalidKbChunkError("KbChunk.id não pode ser vazio")
        if not self.source.strip():
            raise InvalidKbChunkError("KbChunk.source não pode ser vazio")
        if not self.text.strip():
            raise InvalidKbChunkError("KbChunk.text não pode ser vazio")
        if self.embedding is not None:
            _validate_embedding(self.embedding)


def _validate_embedding(embedding: Sequence[float]) -> None:
    if isinstance(embedding, str | bytes):
        raise InvalidKbChunkError("KbChunk.embedding não pode ser str/bytes")
    if len(embedding) == 0:
        raise InvalidKbChunkError("KbChunk.embedding, quando presente, não pode ser vazio")
    for value in embedding:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise InvalidKbChunkError(f"KbChunk.embedding só aceita números: {value!r}")
        if not math.isfinite(value):
            raise InvalidKbChunkError(f"KbChunk.embedding não pode ter NaN/infinito: {value!r}")
