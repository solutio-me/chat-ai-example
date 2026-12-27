-- Migration 002: kb_chunks (RAG, ticket R3). `vector` já existe (infra/db/init, D1).
--
-- Chave de upsert idempotente é `content_hash` (sha256 do texto do trecho), não
-- `chunk_id`: o chunker (R1) numera os trechos pela ordem em que aparecem no
-- documento fonte, então inserir uma seção antes de outra desloca os números sem
-- mudar o conteúdo de cada trecho. Com `content_hash` como chave, o mesmo texto
-- sempre cai na mesma linha (upsert a atualiza, nunca duplica); `chunk_id` fica só
-- como referência legível (devolvido pelo `Retriever` e por `make ask-kb`), nunca
-- como chave. A ingestão (`infrastructure/postgres/knowledge_ingest.py`) também usa
-- `content_hash` para remover órfãos: qualquer linha cujo hash não esteja no lote
-- atual veio de um trecho que não existe mais na fonte.
--
-- Índice: EXATO, de propósito — nenhum índice ANN (ivfflat/hnsw) sobre `embedding`.
-- A base é uma dúzia de trechos; um `ORDER BY embedding <=> $1` faz varredura
-- sequencial e dá sempre o vizinho mais próximo de verdade (recall 100%), rápido o
-- bastante para essa escala. Um índice ANN trocaria exatidão por velocidade que esta
-- base não precisa, e tornaria "mesma consulta 3x devolve os mesmos trechos na mesma
-- ordem" (critério de aceite) sujeito ao não-determinismo típico de ivfflat/hnsw sob
-- parâmetros de busca aproximada. Reavaliar se a base crescer para milhares de chunks.

CREATE TABLE IF NOT EXISTS kb_chunks (
    content_hash TEXT PRIMARY KEY,
    chunk_id TEXT NOT NULL,
    source TEXT NOT NULL,
    heading TEXT NOT NULL,
    text TEXT NOT NULL,
    -- Dimensão fixa em 384 porque é um literal de tipo SQL, não uma variável: deve
    -- ficar igual a `EMBEDDING_DIMENSION`
    -- (infrastructure/embeddings/constants.py, R2). Trocar o modelo de embeddings por
    -- um de dimensão diferente exige uma migration nova recriando esta coluna.
    embedding vector(384) NOT NULL
);
