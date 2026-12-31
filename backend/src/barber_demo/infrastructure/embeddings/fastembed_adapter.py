"""Adaptador real de `EmbeddingModel` (R2): `fastembed` (ONNX), 100% local.

Offline por padrão (`allow_download=False`): assume que o cache já foi preenchido por
`make models` (`download.py`) e nunca acessa a rede sozinho — propriedade de segurança
deliberada para a gravação ao vivo (sem dependência silenciosa de internet). `threads=1`
também é proposital: elimina a não-determinismo de ponto flutuante que a redução
paralela do ONNX Runtime pode introduzir entre execuções, exigido pelo critério de
aceite "mesmo texto gera o mesmo vetor em 3 execuções" (provado em
`tests/unit/infrastructure/embeddings/test_fastembed_adapter.py`, que roda o cálculo em
3 processos separados, não só 3 chamadas no mesmo processo).

Ticket #44: `EMBEDDING_MODEL_NAME` agora é da família E5 (`intfloat/multilingual-
e5-large`), que foi treinada com um prefixo diferente para pergunta e para
documento — sem ele, o modelo ainda roda, mas com qualidade de retrieval muito pior
(é assim que foi treinado). Por isso `embed()` (sempre uma PERGUNTA — é o que
`KnowledgeRetriever.retrieve()` chama) usa o prefixo `"query: "`, e `embed_many()`
(sempre DOCUMENTOS/trechos da KB — é o que a ingestão chama) usa `"passage: "`. As
duas deixaram de ser a mesma chamada por baixo (antes, `embed()` só delegava para
`embed_many([text])[0]`) — mesmo texto embedado por um ou outro método agora produz
vetores DIFERENTES de propósito (é a assimetria pergunta/documento que faz o
retrieval funcionar bem); só modelos da família E5 recebem esse prefixo —
`_requires_e5_prefix` decide pelo nome do modelo, nunca por variável de ambiente.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from fastembed import TextEmbedding

from barber_demo.infrastructure.embeddings.constants import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL_NAME,
)

logger = logging.getLogger(__name__)

# backend/src/barber_demo/infrastructure/embeddings/fastembed_adapter.py -> backend/
_BACKEND_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CACHE_DIR: Final[Path] = _BACKEND_ROOT / ".cache" / "fastembed"

_E5_QUERY_PREFIX: Final[str] = "query: "
_E5_PASSAGE_PREFIX: Final[str] = "passage: "


def _l2_normalize(vector: list[float]) -> list[float]:
    """Normaliza para a esfera unitária explicitamente, sem confiar no ONNX runtime
    normalizar por conta própria: `BAAI/bge-small-en-v1.5`/a conversão MiniLM
    devolviam vetor já normalizado, mas a conversão ONNX da família E5 (`Qdrant/
    multilingual-e5-large-onnx`, usada pelo fastembed para `intfloat/
    multilingual-e5-large`) não devolve — achado ao recalibrar no ticket #44 (norma
    ~29, não ~1). Fazer aqui, uma vez, independe de qual modelo está configurado."""
    norm = sum(value * value for value in vector) ** 0.5
    if norm == 0.0:
        return vector
    return [value / norm for value in vector]


def _requires_e5_prefix(model_name: str) -> bool:
    """Só a família E5 (`intfloat/*-e5-*`) foi treinada com o prefixo
    `"query: "`/`"passage: "` — aplicá-lo a outro modelo (ex.: um `BAAI/bge-*` ou um
    modelo de paráfrase) não quebraria nada tecnicamente, mas também não ajudaria, e
    mudaria o texto literal que entra no modelo sem necessidade. Decidido pelo nome,
    nunca por variável de ambiente (ver `constants.py`)."""
    return "e5" in model_name.lower()


class EmbeddingDimensionError(RuntimeError):
    """O modelo carregado devolveu uma dimensão diferente de `EMBEDDING_DIMENSION`.

    Protege a constante que a migration do R3/#44 usa para a coluna
    `vector(EMBEDDING_DIMENSION)`: falha aqui, cedo e com mensagem clara, em vez de
    um erro confuso do pgvector mais adiante (ex.: alguém troca `model_name` por um
    modelo de outra dimensão sem atualizar a constante).
    """


class FastEmbedAdapter:
    """Implementa o port `EmbeddingModel` (`application.ports`) sobre `fastembed`.

    Não herda do `Protocol`: a conformidade é estrutural (duck typing) e provada em
    teste via `isinstance(adapter, EmbeddingModel)`.

    Efeito colateral global conhecido (apontado na revisão): por padrão (`allow_download`
    falso, o caso comum), o construtor define a variável de ambiente `HF_HUB_OFFLINE` no
    PROCESSO inteiro, não só nesta instância — é o único mecanismo que o huggingface_hub
    expõe para forçar modo offline. Instanciar mais de um `FastEmbedAdapter` no mesmo
    processo é seguro (`setdefault` não sobrescreve), mas quem depender de outra biblioteca
    baseada em huggingface_hub no mesmo processo deve saber que essa variável pode já
    estar setada.
    """

    def __init__(
        self,
        model_name: str = EMBEDDING_MODEL_NAME,
        cache_dir: str | Path | None = None,
        *,
        allow_download: bool = False,
    ) -> None:
        # Efeito colateral global de propósito: HF_HUB_OFFLINE é lido pelo huggingface_hub
        # (dependência do fastembed) a nível de processo, não por instância — é o único
        # mecanismo que existe para forçar modo offline. `setdefault` nunca sobrescreve um
        # valor que o processo (ou quem o chamou) já tenha definido explicitamente.
        if not allow_download:
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
        resolved_cache_dir = Path(cache_dir) if cache_dir is not None else DEFAULT_CACHE_DIR
        resolved_cache_dir.mkdir(parents=True, exist_ok=True)
        self._needs_e5_prefix = _requires_e5_prefix(model_name)

        start = time.perf_counter()
        try:
            self._model = TextEmbedding(
                model_name=model_name,
                cache_dir=str(resolved_cache_dir),
                threads=1,
            )
        except Exception as exc:
            if allow_download:
                raise
            raise RuntimeError(
                f"Não foi possível carregar o modelo de embeddings {model_name!r} em "
                f"modo offline (cache_dir={resolved_cache_dir}). Rode `make models` "
                "para baixar o modelo uma vez antes de usar o adaptador offline."
            ) from exc
        load_seconds = time.perf_counter() - start
        logger.info(
            "embeddings.model_loaded",
            extra={
                "fields": {
                    "model": model_name,
                    "cache_dir": str(resolved_cache_dir),
                    "load_seconds": round(load_seconds, 3),
                }
            },
        )

    def embed(self, text: str) -> Sequence[float]:
        """Embeda uma PERGUNTA (`KnowledgeRetriever.retrieve()` é o único chamador
        real) — prefixo `"query: "` para modelos E5 (ver `_requires_e5_prefix`)."""
        return self._embed_batch([text], prefix=_E5_QUERY_PREFIX)[0]

    def embed_many(self, texts: Sequence[str]) -> Sequence[Sequence[float]]:
        """Embeda DOCUMENTOS/trechos da KB (a ingestão é o único chamador real) —
        prefixo `"passage: "` para modelos E5. Nunca a mesma chamada que `embed()`
        por baixo (ver docstring do módulo): mesmo texto, prefixo diferente, vetor
        diferente, de propósito."""
        return self._embed_batch(texts, prefix=_E5_PASSAGE_PREFIX)

    def _embed_batch(self, texts: Sequence[str], *, prefix: str) -> Sequence[Sequence[float]]:
        if not texts:
            return []
        inputs = [f"{prefix}{text}" for text in texts] if self._needs_e5_prefix else list(texts)
        start = time.perf_counter()
        vectors: list[list[float]] = [vector.tolist() for vector in self._model.embed(inputs)]
        elapsed = time.perf_counter() - start
        logger.info(
            "embeddings.batch_embedded",
            extra={"fields": {"count": len(texts), "seconds": round(elapsed, 4)}},
        )
        for vector in vectors:
            if len(vector) != EMBEDDING_DIMENSION:
                raise EmbeddingDimensionError(
                    f"Modelo devolveu dimensão {len(vector)}, esperado "
                    f"EMBEDDING_DIMENSION={EMBEDDING_DIMENSION}"
                )
        return [_l2_normalize(vector) for vector in vectors]
