"""`KnowledgeRetriever`: implementação de `application.ports.Retriever` (RAG).

Pergunta -> embedding (via `EmbeddingModel`, R2) -> top-k por similaridade (via
`KnowledgeRepository`, R3) -> threshold. Nenhum trecho com score abaixo do threshold
é devolvido: uma lista vazia É a recusa (o chamador — `AgentService.build_system_prompt`,
G1 — já trata "nenhum resultado do Retriever" como "sem contexto", injetando
`NO_CONTEXT_MARKER`). Este módulo não decide o que fazer com a recusa, só a sinaliza.

R3b (#30): antes de embedar e consultar o repositório, `retrieve()` passa a mensagem
por `is_third_party_schedule_request` (regra determinística, sem LLM e sem KB — ver
`privacy_guard.py`). Se bater, devolve `[]` direto, sem gastar embedding nem ida ao
banco: o motivo é que o retrieval por similaridade nunca teve como distinguir com
segurança "agendamento de outra pessoa" (que não tem, e não deve ter, chunk de
resposta) de uma pergunta legítima só por proximidade vetorial — foi exatamente essa
limitação que fez uma paráfrase do eval 9 recuperar "Payment" acima do threshold.
"""

from __future__ import annotations

from collections.abc import Sequence

from barber_demo.application.knowledge.privacy_guard import is_third_party_schedule_request
from barber_demo.application.ports import EmbeddingModel, KnowledgeRepository
from barber_demo.domain.retrieval_result import RetrievalResult

# Recalibrados no ticket #44 para o novo modelo multilíngue (`intfloat/
# multilingual-e5-large` — ver `infrastructure/embeddings/constants.py`), que produz
# uma escala de similaridade bem diferente do modelo anterior (`BAAI/
# bge-small-en-v1.5`): scores de match ficaram bem mais altos (~0.80-0.87), e
# perguntas genuinamente fora de escopo também sobem bastante (~0.65-0.78) —
# típico de modelos da família E5. threshold=0.79 e top_k=3: medido contra a base
# ingerida de verdade (11 trechos) com `make ask-kb`, deixa toda pergunta que deve
# casar (evals 1, 2, 5, em inglês/pt-BR/es) acima (pior caso 0.8054, "Do you do
# tattoos?"), e perguntas fora de escopo abaixo (pior caso 0.7823, uma pergunta
# sobre criptomoeda inventada para testar a margem — nenhum dos 10 evals testa
# recusa por tópico genérico fora de escopo; os evals 9 e 10 são interceptados
# ANTES do retrieval por mecanismos determinísticos separados — guarda de
# privacidade e regra de política — então o próprio score deles é irrelevante para
# esta calibração). Margem de ~0.023 entre os dois piores casos. Evidência e scores
# completos no docstring de `infrastructure/postgres/knowledge_ingest.py` (seção
# "Calibração", ticket #44). threshold/top_k do R3/R3b (0.59/3, modelo antigo)
# ficam só como referência histórica no mesmo docstring — reconferir com
# `make ask-kb` se `backend/kb/barber-house.md` mudar de novo, ou se o modelo de
# embeddings mudar.
DEFAULT_TOP_K = 3
DEFAULT_SIMILARITY_THRESHOLD = 0.79


class KnowledgeRetriever:
    """Implementa o port `Retriever` sobre um `EmbeddingModel` e um `KnowledgeRepository`.

    Não herda do `Protocol`: conformidade estrutural, como os demais adaptadores do
    projeto (ver `FastEmbedAdapter`).
    """

    def __init__(
        self,
        embedding_model: EmbeddingModel,
        knowledge_repository: KnowledgeRepository,
        *,
        similarity_threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
    ) -> None:
        self._embedding_model = embedding_model
        self._knowledge_repository = knowledge_repository
        self._similarity_threshold = similarity_threshold

    def retrieve(self, query: str, top_k: int = DEFAULT_TOP_K) -> Sequence[RetrievalResult]:
        if is_third_party_schedule_request(query):
            return []
        embedding = self._embedding_model.embed(query)
        results = self._knowledge_repository.search_by_embedding(embedding, top_k)
        # `search_by_embedding` já devolve em ordem determinística (score desc,
        # content_hash asc no empate — ver PostgresKnowledgeRepository); o filtro de
        # threshold abaixo preserva essa ordem, só removendo o que fica de fora.
        return [result for result in results if result.score >= self._similarity_threshold]
