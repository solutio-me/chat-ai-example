"""Identidade do modelo de embeddings: nome e dimensão.

Decisão registrada na memória do projeto e em `docs/arquitetura-demo.md` (D8):
`fastembed` (ONNX) em vez de `sentence-transformers` (PyTorch) — mais leve, sem CUDA,
cold start rápido.

Ticket #44 (idioma): trocado de `BAAI/bge-small-en-v1.5` (só inglês, 384 dims) para
`intfloat/multilingual-e5-large` (multilíngue, 1024 dims). Achado ao vivo
(`make ask-kb` com uma pergunta em pt-BR): o modelo monolíngue de inglês não
aproxima semanticamente uma pergunta em pt-BR/es do trecho certo da KB (scores muito
abaixo do threshold, e nem os trechos certos apareciam no top-3), quebrando
"atende por RAG" nesses idiomas mesmo com a KB em inglês (decisão do usuário: KB
fica em inglês, só a resposta muda de idioma).

Primeiro candidato testado, `sentence-transformers/paraphrase-multilingual-MiniLM-
L12-v2` (mesma dimensão 384, sem precisar migrar o schema), foi REJEITADO: medido
offline contra os 11 trechos da KB, a pergunta "Do you do tattoos?" (deve casar com
"What We Don't Offer") pontuava 0.28 — mais baixo que a PIOR pergunta que deve ser
recusada (0.35). Nenhum valor de threshold separa os dois casos; não é um problema
de calibração, é o modelo (treinado para paráfrase/similaridade textual, não para
retrieval assimétrico pergunta→trecho). `intfloat/multilingual-e5-large` — treinado
especificamente para retrieval, com os prefixos `"query: "`/`"passage: "` que a
família E5 exige (`FastEmbedAdapter` adiciona cada um no lugar certo) — separa os
dois casos com folga em inglês, pt-BR e es (scores medidos em
`application/knowledge/retriever.py`).

Custo aceito da escolha: 1024 dims (não 384) exige migration recriando a coluna
`kb_chunks.embedding` (`migrations/004_kb_embedding_dimension.sql`) e reingestão
completa da KB (`make ingest`) — embeddings antigos não convertem entre dimensões.
Modelo bem mais pesado (~2,2GB vs. ~0,13GB do anterior) e mais lento para carregar a
frio; aceitável para esta demo (`make models` baixa uma vez, cache local depois).

As duas constantes abaixo andam juntas de propósito: `EMBEDDING_DIMENSION` é a
dimensão da coluna `vector(1024)` que a migration acima cria, então só pode mudar
junto com `EMBEDDING_MODEL_NAME` (trocar o modelo sem atualizar a dimensão quebra o
adaptador em `fastembed_adapter.FastEmbedAdapter`, que valida a forma do vetor
contra esta constante). Por isso nenhuma das duas é lida de variável de ambiente.
"""

from __future__ import annotations

from typing import Final

EMBEDDING_MODEL_NAME: Final[str] = "intfloat/multilingual-e5-large"
EMBEDDING_DIMENSION: Final[int] = 1024
