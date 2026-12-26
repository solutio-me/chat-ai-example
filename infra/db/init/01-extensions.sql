-- Extensões exigidas pelo demo. Sem schema de aplicação (isso é B3).
-- vector: RAG (embeddings). btree_gist: constraint de exclusão que impede
-- horários sobrepostos na agenda.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS btree_gist;
