"""Adaptador Postgres do port `KnowledgeRepository` (`application/ports.py`), e das
operações extras que só a ingestão (`knowledge_ingest.py`) precisa — upsert em lote
por `content_hash` e remoção de órfãos. Essas duas não fazem parte do port: nenhum
caso de uso de runtime (`Retriever`) precisa delas, só o script de ingestão.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool

from barber_demo.domain.kb_chunk import KbChunk
from barber_demo.domain.retrieval_result import RetrievalResult

_SELECT_COLUMNS = "content_hash, chunk_id, source, heading, text"


def content_hash(text: str) -> str:
    """Chave de upsert idempotente de um trecho: sha256 do texto (ver migration 002).

    Usada tanto pela ingestão (decide o que é novo/mudou/sumiu) quanto por quem
    monta um `KbChunk` para `add_chunk()` — a mesma função nos dois lados, para a
    chave nunca divergir por um detalhe de encoding/normalização.
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class PostgresKnowledgeRepository:
    """Implementa `KnowledgeRepository` sobre a tabela `kb_chunks` (migration 002).

    Cada conexão obtida do pool precisa de `register_vector(conn)` antes de ler ou
    escrever a coluna `embedding` (adapta `list[float]` <-> `vector` do pgvector); o
    pool em si (`connection.build_pool`, fora do escopo deste ticket) não registra
    esse tipo, então cada método faz a própria chamada por conexão.

    Débito conhecido, não bloqueante (registrado no ticket R3b, #30): a chave de
    upsert é `content_hash` = sha256 só do TEXTO do trecho (`content_hash()` acima),
    sem `source`/`heading`. Dois trechos byte-idênticos de fontes/arquivos `.md`
    diferentes colapsam na MESMA linha (o último upsert do lote vence `chunk_id`/
    `source`/`heading`) em vez de virar duas linhas. Para a base atual (um único
    arquivo, `backend/kb/barber-house.md`) isso nunca acontece; só vira risco se um
    segundo `.md` repetir um parágrafo inteiro de outro, palavra por palavra. Não
    corrigido aqui porque exigiria mudar a chave de upsert (migration) sem nenhum
    caso real que o justifique hoje.
    """

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def add_chunk(self, chunk: KbChunk) -> None:
        if chunk.embedding is None:
            raise ValueError("KbChunk.embedding não pode ser None para add_chunk()")
        with self._pool.connection() as conn:
            register_vector(conn)
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    INSERT INTO kb_chunks ({_SELECT_COLUMNS}, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (content_hash) DO UPDATE SET
                        chunk_id = EXCLUDED.chunk_id,
                        source = EXCLUDED.source,
                        heading = EXCLUDED.heading,
                        text = EXCLUDED.text,
                        embedding = EXCLUDED.embedding
                    """,
                    (
                        content_hash(chunk.text),
                        chunk.id,
                        chunk.source,
                        chunk.heading,
                        chunk.text,
                        list(chunk.embedding),
                    ),
                )

    def search_by_embedding(
        self, embedding: Sequence[float], top_k: int
    ) -> Sequence[RetrievalResult]:
        """Top-`top_k` por distância de cosseno (pgvector `<=>`), convertida em score
        de similaridade (`1 - distância`). Desempate determinístico por `content_hash`
        quando a distância empata (score igual) — necessário para "mesma consulta 3x
        devolve os mesmos trechos na mesma ordem" (critério de aceite do R3): sem uma
        chave de desempate explícita, a ordem de linhas empatadas não é garantida pelo
        Postgres entre execuções.
        """
        if top_k <= 0:
            raise ValueError(f"top_k deve ser positivo: {top_k!r}")
        with self._pool.connection() as conn:
            register_vector(conn)
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT {_SELECT_COLUMNS}, embedding <=> %(embedding)s::vector AS distance
                    FROM kb_chunks
                    ORDER BY distance ASC, content_hash ASC
                    LIMIT %(top_k)s
                    """,
                    {"embedding": list(embedding), "top_k": top_k},
                )
                rows = cur.fetchall()
        return [_to_retrieval_result(row) for row in rows]

    def replace_all(self, chunks: Sequence[KbChunk]) -> tuple[int, int]:
        """Upsert de todo `chunks` por `content_hash` + remoção de qualquer linha cujo
        `content_hash` não esteja em `chunks` (órfão: trecho que não existe mais na
        fonte). Usada só pela ingestão (`knowledge_ingest.py`) — faz as duas coisas
        numa única conexão/transação para a base nunca ficar num estado parcial
        (upsert sem a limpeza de órfãos correspondente, ou vice-versa).

        Devolve `(upserted, deleted)`.

        Levanta `ValueError` se `chunks` vier vazio: sem isso, a base inteira seria
        apagada (`DELETE FROM kb_chunks` sem filtro) sempre que a ingestão não
        produzir nenhum trecho — não só quando não há `.md` nenhum (já tratado em
        `knowledge_ingest.ingest`), mas também num `.md` vazio, um bug do chunker, ou
        um `kb_dir` apontando para o lugar errado. Esvaziar a base de propósito não é
        um caso de uso desta ingestão; se algum dia for preciso, deve ser uma ação
        explícita separada, não o efeito colateral de uma lista vazia por acidente.
        """
        if not chunks:
            raise ValueError(
                "replace_all() recebeu uma lista vazia de chunks — recusado para não "
                "apagar a base inteira sem querer. Se o esvaziamento for intencional, "
                "use uma operação explícita de limpeza total."
            )
        rows = [
            (
                content_hash(chunk.text),
                chunk.id,
                chunk.source,
                chunk.heading,
                chunk.text,
                chunk.embedding,
            )
            for chunk in chunks
        ]
        for _, _, _, _, _, embedding in rows:
            if embedding is None:
                raise ValueError("KbChunk.embedding não pode ser None para replace_all()")
        current_hashes = [row[0] for row in rows]

        with self._pool.connection() as conn:
            register_vector(conn)
            with conn.cursor() as cur:
                for row_hash, chunk_id, source, heading, text, embedding in rows:
                    cur.execute(
                        f"""
                        INSERT INTO kb_chunks ({_SELECT_COLUMNS}, embedding)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (content_hash) DO UPDATE SET
                            chunk_id = EXCLUDED.chunk_id,
                            source = EXCLUDED.source,
                            heading = EXCLUDED.heading,
                            text = EXCLUDED.text,
                            embedding = EXCLUDED.embedding
                        """,
                        (row_hash, chunk_id, source, heading, text, list(embedding)),  # type: ignore[arg-type]
                    )
                upserted = len(rows)
                cur.execute(
                    "DELETE FROM kb_chunks WHERE content_hash <> ALL (%s)",
                    (current_hashes,),
                )
                deleted = cur.rowcount
        return upserted, deleted


def _to_retrieval_result(row: tuple[str, str, str, str, str, float]) -> RetrievalResult:
    _content_hash, chunk_id, source, heading, text, distance = row
    chunk = KbChunk(id=chunk_id, source=source, heading=heading, text=text)
    return RetrievalResult(chunk=chunk, score=1.0 - float(distance))
