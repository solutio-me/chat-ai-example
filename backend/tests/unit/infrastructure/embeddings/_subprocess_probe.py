"""Script auxiliar, executado como subprocesso isolado por
`test_fastembed_adapter.test_same_text_yields_same_vector_across_three_separate_processes`:
embeda um texto com o adaptador real e imprime o vetor em JSON.

Não é um teste (não começa com `test_`): pytest não o coleta. Precisa rodar em
processo próprio (não só "3 chamadas no mesmo processo") para provar determinismo
entre execuções de verdade, não só dentro de uma instância de modelo já carregada.
"""

from __future__ import annotations

import json
import sys

from barber_demo.infrastructure.embeddings.fastembed_adapter import FastEmbedAdapter


def main() -> None:
    text = sys.argv[1]
    adapter = FastEmbedAdapter()
    print(json.dumps(list(adapter.embed(text))))


if __name__ == "__main__":
    main()
