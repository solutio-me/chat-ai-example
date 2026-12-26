"""Fake determinístico de `EmbeddingModel`: sem ONNX, sem rede, sem download.

Só `hashlib`/`math` (nenhuma dependência de `fastembed`), para que importar este
módulo nunca pague o custo do modelo real — é o "stub rápido para o resto da suíte"
pedido pelo ticket R2, reutilizável por qualquer teste futuro (ex.: R3) que só precisa
de ALGUM embedding coerente (mesma dimensão, normalizado, determinístico), não do
modelo de verdade.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence

from barber_demo.infrastructure.embeddings.constants import EMBEDDING_DIMENSION


class StubEmbeddingModel:
    """Implementa o port `EmbeddingModel` com um vetor pseudo-aleatório por hash.

    Mesmo texto -> sempre o mesmo vetor (em qualquer instância, inclusive entre
    processos: não depende de estado, só do próprio texto). Textos diferentes ->
    vetores diferentes. Dimensão e normalização iguais às do adaptador real, para
    servir de substituto fiel em qualquer teste que apenas precisa de um
    `EmbeddingModel` plausível.
    """

    def embed(self, text: str) -> Sequence[float]:
        return self.embed_many([text])[0]

    def embed_many(self, texts: Sequence[str]) -> Sequence[Sequence[float]]:
        return [_fake_vector(text) for text in texts]


def _fake_vector(text: str) -> list[float]:
    values: list[float] = []
    seed = text.encode("utf-8")
    block = 0
    while len(values) < EMBEDDING_DIMENSION:
        digest = hashlib.sha256(seed + block.to_bytes(4, "big")).digest()
        for offset in range(0, len(digest), 4):
            if len(values) >= EMBEDDING_DIMENSION:
                break
            raw = int.from_bytes(digest[offset : offset + 4], "big")
            values.append(raw / 0xFFFFFFFF * 2 - 1)
        block += 1
    norm = math.sqrt(sum(value * value for value in values))
    return [value / norm for value in values]
