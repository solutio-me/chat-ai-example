"""Ponto de entrada do alvo `make models`.

Única parte do projeto autorizada a acessar a rede para buscar o modelo de
embeddings: baixa (ou reaproveita, se já presente) o modelo para o cache local
(`DEFAULT_CACHE_DIR`, ignorado pelo git) e confirma com uma consulta real que tudo
funciona, imprimindo os tempos de carga e de consulta — relevantes para a gravação ao
vivo, onde uma consulta lenta ou um download inesperado seria visível na tela.

A partir daqui o cache está pronto e `FastEmbedAdapter()` (sem `allow_download`) roda
100% offline, como no resto do app e nos testes.
"""

from __future__ import annotations

import time

from barber_demo.infrastructure.embeddings.constants import EMBEDDING_DIMENSION
from barber_demo.infrastructure.embeddings.fastembed_adapter import (
    DEFAULT_CACHE_DIR,
    FastEmbedAdapter,
)

_CALIBRATION_TEXT = "How much is a haircut?"


def main() -> None:
    print(f"Baixando/confirmando modelo de embeddings em {DEFAULT_CACHE_DIR} ...")

    start = time.perf_counter()
    adapter = FastEmbedAdapter(allow_download=True)
    load_seconds = time.perf_counter() - start

    start = time.perf_counter()
    vector = adapter.embed(_CALIBRATION_TEXT)
    query_seconds = time.perf_counter() - start

    if len(vector) != EMBEDDING_DIMENSION:
        raise SystemExit(
            f"Dimensão inesperada: {len(vector)} (esperado {EMBEDDING_DIMENSION})"
        )

    print(f"Carregamento do modelo: {load_seconds:.3f}s")
    print(f"Uma consulta (dimensão {EMBEDDING_DIMENSION}): {query_seconds:.3f}s")
    print(f"Cache pronto em {DEFAULT_CACHE_DIR}. A partir de agora o adaptador roda 100% offline.")


if __name__ == "__main__":
    main()
