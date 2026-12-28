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

# Calibrados contra `backend/kb/retrieval_questions.yaml` (R1), rodando `make ask-kb`
# para as 5 perguntas de referência (evals 1, 2, 5 — devem casar; 9, 10 — devem
# recusar) sobre a base ingerida de verdade (11 trechos). Evidência e scores medidos,
# docstring completo em `infrastructure/postgres/knowledge_ingest.py` (seção
# "Calibração"). threshold=0.59 e top_k=3 mantidos sem mudança no R3b/#30: um reforço
# de conteúdo (não do threshold) em "What We Don't Offer" aumentou a margem de eval 5
# e 10; eval 1/2/9 ficaram no mesmo valor de antes (não pioraram) — uma tentativa de
# movê-los via texto que ecoava as perguntas foi revertida por overfitting (rejeitada
# em revisão). Validado também contra um conjunto escrito à parte
# (`backend/kb/retrieval_validation.yaml`), incluindo um achado negativo registrado no
# docstring de `knowledge_ingest.py`; reconferir com `make ask-kb` se
# `backend/kb/barber-house.md` mudar de novo.
DEFAULT_TOP_K = 3
DEFAULT_SIMILARITY_THRESHOLD = 0.59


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
