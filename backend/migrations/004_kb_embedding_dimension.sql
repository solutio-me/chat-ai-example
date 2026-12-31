-- Migration 004: kb_chunks.embedding de vector(384) para vector(1024) (ticket #44).
--
-- Ticket #44 (idioma): trocado o modelo de embeddings de `BAAI/bge-small-en-v1.5`
-- (384 dims, só inglês) para `intfloat/multilingual-e5-large` (1024 dims,
-- multilíngue) — achado ao vivo: um modelo monolíngue de inglês não aproxima
-- semanticamente uma pergunta em pt-BR/es do trecho certo da KB em inglês
-- (scores muito abaixo do threshold, e nem os trechos certos no top-3); o primeiro
-- candidato multilíngue testado (`paraphrase-multilingual-MiniLM-L12-v2`, mesma
-- dimensão 384, sem precisar migrar) tinha um problema pior, sem solução por
-- threshold: a pergunta "Do you do tattoos?" (deve casar) pontuava mais baixo que a
-- pior pergunta que deve ser recusada. `multilingual-e5-large` (treinado
-- especificamente para retrieval, não paráfrase/STS) separa os dois casos com
-- folga em en/pt-BR/es — ver `application/knowledge/retriever.py` para os números.
--
-- Coluna recriada (não ALTER ... TYPE): pgvector não converte vetores existentes
-- entre dimensões — os embeddings antigos (384 dims) não têm sentido nenhum numa
-- coluna de 1024 dims, então a linha inteira precisa ser reingerida (`make ingest`)
-- de qualquer forma. `TRUNCATE` + `DROP`/`ADD COLUMN` deixa isso explícito: depois
-- desta migration, `kb_chunks` está vazia até rodar `make ingest` de novo.
TRUNCATE TABLE kb_chunks;

ALTER TABLE kb_chunks DROP COLUMN embedding;
ALTER TABLE kb_chunks ADD COLUMN embedding vector(1024) NOT NULL;
