"""Chunking puro da base de conhecimento fictícia (`backend/kb/`).

Sem I/O e sem dependência de embeddings: só divide um documento Markdown em
`KnowledgeChunk`s determinísticos. Gerar embeddings (R2) e persistir no pgvector (R3)
ficam fora daqui.
"""

from __future__ import annotations

from barber_demo.domain.knowledge.chunk import KnowledgeChunk
from barber_demo.domain.knowledge.chunker import chunk_markdown
from barber_demo.domain.knowledge.exceptions import ChunkingError, InvalidKnowledgeChunkError

__all__ = [
    "ChunkingError",
    "InvalidKnowledgeChunkError",
    "KnowledgeChunk",
    "chunk_markdown",
]
