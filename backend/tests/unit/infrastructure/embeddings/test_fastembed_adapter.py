"""Testes do adaptador real (`FastEmbedAdapter`, fastembed/ONNX).

A guarda offline roda sempre (não precisa do modelo real). Os demais são `slow`: usam
o modelo de verdade a partir de `DEFAULT_CACHE_DIR`, o mesmo cache que `make models`
preenche — não um `tmp_path` descartável, porque o ponto é provar o fluxo real de QA
("rodar `make models` do zero e depois offline"), não só a lógica do adaptador.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from barber_demo.application.ports import EmbeddingModel
from barber_demo.infrastructure.embeddings.constants import EMBEDDING_DIMENSION
from barber_demo.infrastructure.embeddings.fastembed_adapter import (
    DEFAULT_CACHE_DIR,
    FastEmbedAdapter,
)

_CALIBRATION_TEXT = "How much is a haircut?"
_PROBE_SCRIPT = Path(__file__).parent / "_subprocess_probe.py"


def test_fails_clearly_when_cache_empty_and_offline(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="make models"):
        FastEmbedAdapter(cache_dir=tmp_path / "empty-cache")


@pytest.fixture(scope="module")
def _cache_ready() -> Path:
    if not DEFAULT_CACHE_DIR.exists() or not any(DEFAULT_CACHE_DIR.iterdir()):
        pytest.skip(
            f"Cache vazio em {DEFAULT_CACHE_DIR}; rode `make models` antes de "
            "`pytest --runslow`."
        )
    return DEFAULT_CACHE_DIR


@pytest.mark.slow
def test_satisfies_embedding_model_port(_cache_ready: Path) -> None:
    assert isinstance(FastEmbedAdapter(), EmbeddingModel)


@pytest.mark.slow
def test_vector_is_normalized_with_right_dimension(_cache_ready: Path) -> None:
    vector = FastEmbedAdapter().embed(_CALIBRATION_TEXT)
    assert len(vector) == EMBEDDING_DIMENSION
    norm = math.sqrt(sum(value * value for value in vector))
    assert math.isclose(norm, 1.0, abs_tol=1e-4)


def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    return dot / (norm_a * norm_b)


@pytest.mark.slow
def test_batch_preserves_input_order(_cache_ready: Path) -> None:
    """`batch[i]` deve corresponder a `texts[i]`, não a outra posição do lote.

    Compara por similaridade de cosseno, não igualdade exata: o ONNX Runtime usa um
    caminho numérico diferente conforme a forma do lote (tamanho/padding), então
    `embed_many(texts)[i]` e `embed(texts[i])` podem divergir na 4ª-5ª casa decimal
    mesmo sendo, semanticamente, o mesmíssimo vetor (cos ~0.999999) — isso não é a
    não-determinismo que o `threads=1` elimina (essa é sobre repetir a MESMA forma de
    chamada, provada em `test_same_text_yields_same_vector_...`), é só uma
    característica aceita de inferência em lote. Um bug de reordenação real apareceria
    como cosseno baixo (~0.4-0.7, visto ao comparar com a posição ERRADA abaixo).
    """
    adapter = FastEmbedAdapter()
    texts = [
        "How much is a haircut?",
        "What are your opening hours?",
        "Do you take walk-ins?",
        "Where are you located?",
    ]
    batch = adapter.embed_many(texts)
    individually = [adapter.embed(text) for text in texts]

    for i in range(len(texts)):
        own_similarity = _cosine_similarity(batch[i], individually[i])
        assert own_similarity > 0.999, f"índice {i}: cos={own_similarity} (esperado > 0.999)"
        for j in range(len(texts)):
            if j != i:
                other_similarity = _cosine_similarity(batch[i], individually[j])
                assert other_similarity < own_similarity, (
                    f"índice {i} parece mais perto da posição {j} do que da sua própria"
                )


@pytest.mark.slow
def test_same_text_yields_same_vector_across_three_separate_processes(
    _cache_ready: Path,
) -> None:
    outputs = []
    for _ in range(3):
        result = subprocess.run(
            [sys.executable, str(_PROBE_SCRIPT), _CALIBRATION_TEXT],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        outputs.append(json.loads(result.stdout))
    assert outputs[0] == outputs[1] == outputs[2]


@pytest.mark.slow
def test_works_fully_offline_with_warm_cache(
    _cache_ready: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    vector = FastEmbedAdapter(allow_download=True).embed(_CALIBRATION_TEXT)
    assert len(vector) == EMBEDDING_DIMENSION
