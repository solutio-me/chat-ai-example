"""Um resultado de busca semântica: um `KbChunk` e o quão perto ele está da pergunta."""

from __future__ import annotations

import math
from dataclasses import dataclass

from barber_demo.domain.exceptions import InvalidRetrievalResultError
from barber_demo.domain.kb_chunk import KbChunk


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    """Um `KbChunk` recuperado para uma pergunta, com seu `score` de similaridade.

    A escala de `score` (cosseno, distância etc.) é decisão do `Retriever` (R3); este
    tipo só carrega o par chunk+score para quem decide usar ou recusar (threshold).
    """

    chunk: KbChunk
    score: float

    def __post_init__(self) -> None:
        if isinstance(self.score, bool) or not isinstance(self.score, int | float):
            raise InvalidRetrievalResultError(
                f"RetrievalResult.score deve ser numérico: {self.score!r}"
            )
        if not math.isfinite(self.score):
            raise InvalidRetrievalResultError(
                f"RetrievalResult.score não pode ser NaN/infinito: {self.score!r}"
            )
