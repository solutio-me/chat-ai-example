"""Identidade do modelo de embeddings: nome e dimensão.

Decisão registrada na memória do projeto e em `docs/arquitetura-demo.md` (D8):
`fastembed` (ONNX) em vez de `sentence-transformers` (PyTorch) — mais leve, sem CUDA,
cold start rápido; `BAAI/bge-small-en-v1.5` por já vir com vetores normalizados.

As duas constantes andam juntas de propósito: `EMBEDDING_DIMENSION` é a dimensão da
coluna `vector(384)` que as migrations do R3 criam, então ela só pode mudar junto com
`EMBEDDING_MODEL_NAME` (trocar o modelo sem atualizar a dimensão quebra o adaptador em
`fastembed_adapter.FastEmbedAdapter`, que valida a forma do vetor contra esta
constante). Por isso nenhuma das duas é lida de variável de ambiente.
"""

from __future__ import annotations

from typing import Final

EMBEDDING_MODEL_NAME: Final[str] = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIMENSION: Final[int] = 384
