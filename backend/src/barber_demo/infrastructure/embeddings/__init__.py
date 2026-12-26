"""Adaptadores de `EmbeddingModel` (R2): `fastembed_adapter.FastEmbedAdapter` (real,
ONNX/fastembed, offline) para o app, e `stub.StubEmbeddingModel` (determinístico, sem
I/O) para o resto da suíte. `download.py` é o ponto de entrada do alvo `make models`.
"""
