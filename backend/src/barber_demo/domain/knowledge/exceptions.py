"""Exceções do chunking de documentos da base de conhecimento (`domain.knowledge`)."""

from __future__ import annotations

from barber_demo.domain.exceptions import DomainError


class InvalidKnowledgeChunkError(DomainError):
    """`KnowledgeChunk` com `id`, `source`, `heading` ou `text` vazio/em branco."""


class ChunkingError(DomainError):
    """O documento Markdown não pôde ser dividido em trechos.

    Cobre parâmetros de corte inválidos (`max_chars`/`overlap`) e documento sem
    nenhum conteúdo depois do front matter.
    """
