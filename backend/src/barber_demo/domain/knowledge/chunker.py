"""Função pura que divide um documento Markdown em `KnowledgeChunk`s.

Sem I/O: recebe o texto já lido (quem lê o arquivo de `backend/kb/` é a infraestrutura,
R2/R3). Determinístico — mesma entrada produz sempre a mesma lista de chunks, na mesma
ordem e com os mesmos `id`s — para a mesma base de conhecimento virar sempre a mesma
coisa em 3 execuções seguidas.

Estratégia: primeiro por heading Markdown (`#`..`######`), depois por tamanho dentro de
cada heading (janela deslizante, sem cortar no meio de uma palavra), com sobreposição
para não perder contexto na fronteira entre dois trechos do mesmo heading.
"""

from __future__ import annotations

import re

from barber_demo.domain.knowledge.chunk import KnowledgeChunk
from barber_demo.domain.knowledge.exceptions import ChunkingError

_DEFAULT_MAX_CHARS = 900
_DEFAULT_OVERLAP = 150

_FRONT_MATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*\n?", re.DOTALL)
_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$", re.MULTILINE)

_UNTITLED_HEADING = "Untitled"


def chunk_markdown(
    markdown_text: str,
    *,
    source: str,
    max_chars: int = _DEFAULT_MAX_CHARS,
    overlap: int = _DEFAULT_OVERLAP,
) -> list[KnowledgeChunk]:
    """Divide `markdown_text` em `KnowledgeChunk`s, por heading e depois por tamanho.

    `source` vira o prefixo do `id` de cada chunk (`<source>-<n>`, 1-based, na ordem em
    que o trecho aparece no documento) e o campo `source` do `KnowledgeChunk`.

    Levanta `ChunkingError` se `max_chars`/`overlap` forem inválidos ou se não sobrar
    nenhum conteúdo depois de remover o front matter YAML (quando presente).
    """
    if not source.strip():
        raise ChunkingError("source não pode ser vazio")
    if max_chars <= 0:
        raise ChunkingError(f"max_chars deve ser positivo: {max_chars!r}")
    if overlap < 0 or overlap >= max_chars:
        raise ChunkingError(f"overlap deve estar em [0, max_chars): {overlap!r}")

    body = _FRONT_MATTER_RE.sub("", markdown_text, count=1)
    sections = _split_into_sections(body)
    if not sections:
        raise ChunkingError("documento sem conteúdo para dividir em trechos")

    chunks: list[KnowledgeChunk] = []
    counter = 0
    for heading, section_text in sections:
        for piece in _split_by_size(section_text, max_chars=max_chars, overlap=overlap):
            counter += 1
            chunks.append(
                KnowledgeChunk(
                    id=f"{source}-{counter}",
                    source=source,
                    heading=heading,
                    text=piece,
                )
            )
    return chunks


def _split_into_sections(text: str) -> list[tuple[str, str]]:
    """Agrupa o documento em `(heading, texto)`, um por heading Markdown encontrado."""
    matches = list(_HEADING_RE.finditer(text))
    if not matches:
        stripped = text.strip()
        return [(_UNTITLED_HEADING, stripped)] if stripped else []

    sections: list[tuple[str, str]] = []
    preamble = text[: matches[0].start()].strip()
    if preamble:
        sections.append((_UNTITLED_HEADING, preamble))

    for index, match in enumerate(matches):
        heading = match.group(2).strip()
        body_start = match.end()
        body_end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        section_body = text[body_start:body_end].strip()
        # Um heading sem corpo (seguido direto por outro heading, ou pelo fim do
        # documento) ainda vira um chunk — com o próprio heading como texto — para
        # nenhum heading desaparecer silenciosamente do índice.
        sections.append((heading, section_body or heading))
    return sections


def _split_by_size(text: str, *, max_chars: int, overlap: int) -> list[str]:
    """Divide `text` em pedaços de até `max_chars`, com `overlap` caracteres de sobra.

    Não corta no meio de uma palavra: recua até o último espaço dentro da janela.
    """
    if len(text) <= max_chars:
        return [text]

    pieces: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + max_chars, length)
        if end < length:
            boundary = text.rfind(" ", start, end)
            if boundary > start:
                end = boundary
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= length:
            break
        # Próximo trecho começa `overlap` caracteres antes do fim deste, exceto
        # quando isso não avançaria (texto sem espaços dentro da janela, por
        # exemplo) — aí avança pelo menos 1 caractere, para sempre terminar.
        start = max(end - overlap, start + 1)
    return pieces
