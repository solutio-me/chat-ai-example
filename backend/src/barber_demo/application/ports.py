"""Ports da arquitetura hexagonal: interfaces que `application` depende e
`infrastructure` implementa. Nenhum método aqui tem lógica — isso é dos casos de uso
(B1, B2, B3, R1-R3, G1-G4, H1-H2) que ainda não existem.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol, runtime_checkable

from barber_demo.application.events import AgentEvent
from barber_demo.application.llm import LlmMessage, LlmResponse, ToolResult, ToolSchema
from barber_demo.domain.appointment import Appointment
from barber_demo.domain.handoff import Handoff
from barber_demo.domain.kb_chunk import KbChunk
from barber_demo.domain.retrieval_result import RetrievalResult
from barber_demo.domain.service import Service
from barber_demo.domain.slot import Slot


@runtime_checkable
class Clock(Protocol):
    """Fonte do instante atual. Permite um relógio fixo nos testes e evals (`NOW`)."""

    def now(self) -> datetime: ...


@runtime_checkable
class AppointmentRepository(Protocol):
    """Persistência de `Appointment`. A regra de não sobrepor horários é do caso de uso
    (B1) usando `find_overlapping`, não deste port."""

    def add(self, appointment: Appointment) -> None:
        """Insere ou substitui (upsert por `id`) — é assim que `CancelAppointment`
        (B1) persiste uma troca de status (`BOOKED` → `CANCELLED`), sem um método de
        atualização separado."""
        ...

    def get(self, appointment_id: str) -> Appointment | None: ...

    def find_overlapping(self, slot: Slot) -> Sequence[Appointment]: ...

    def list_for_customer(self, customer_name: str) -> Sequence[Appointment]: ...

    def list_all(self) -> Sequence[Appointment]:
        """Todos os agendamentos, em qualquer status, para o painel da equipe (H1:
        `GET /appointments`). A ordenação por `start_at` é responsabilidade de quem lê,
        não deste port."""
        ...


@runtime_checkable
class AppointmentOwnership(Protocol):
    """Quem (`session_id`) criou, de verdade, cada agendamento ao chamar
    `book_appointment` — a identidade confiável para autorizar `cancel_appointment`
    (ticket G4, #6, correção pedida na revisão do Revisor Python).

    `cancel_appointment` (B1) prova posse comparando `customer_name`, um nome que o
    PRÓPRIO cliente declara em texto livre na conversa; qualquer sessão nova pode se
    declarar com o nome de outro cliente e, sem este port, herdar a posse de qualquer
    agendamento daquele nome (mesmo padrão de falha de B1/B2/G3 — ver "Ownership/
    identidade" na memória do projeto). `session_id` é a única identidade que a
    conversa não deixa o cliente escolher.

    Ausência de registro para um `appointment_id` (ex.: agendamento semeado fora do
    chat, `seed.py`/B3) não é um erro: quem chama decide cair de volta na checagem por
    nome que já existia — este port só fecha o buraco para o que o próprio sistema
    rastreou, nunca substitui essa checagem.

    Escopo explícito (3ª rodada da revisão do Revisor Python): a checagem por nome,
    sozinha, SÓ continua valendo para agendamentos que nunca passaram por
    `book_appointment` desta composição (dados semeados). Qualquer agendamento criado
    pelo chat tem `record()` chamado antes de o cliente ver a confirmação (ver
    `ToolRegistry._record_ownership_or_undo`), então para ele a posse por `session_id`
    é quem decide — a checagem por nome nunca chega a ser o único critério, exceto no
    resíduo descrito em `_record_ownership_or_undo` (falha dupla de gravação e
    compensação), documentado ali como não bloqueante."""

    def record(self, appointment_id: str, session_id: str) -> None: ...

    def session_id_for(self, appointment_id: str) -> str | None: ...


@runtime_checkable
class ServiceCatalog(Protocol):
    """Leitura do catálogo fixo de serviços (corte, barba, corte + barba)."""

    def get(self, service_id: str) -> Service | None: ...

    def list_all(self) -> Sequence[Service]: ...


@runtime_checkable
class HandoffRepository(Protocol):
    """Persistência de `Handoff`. Evitar duplicatas por sessão é regra do caso de uso
    (B2) usando `find_open_for_session`, não deste port. A chave é `session_id`, nunca
    `customer_name`: é texto livre que duas sessões diferentes podem compartilhar."""

    def add(self, handoff: Handoff) -> None: ...

    def find_open_for_session(self, session_id: str) -> Handoff | None: ...

    def list_open(self) -> Sequence[Handoff]: ...


@runtime_checkable
class KnowledgeRepository(Protocol):
    """Armazenamento dos trechos da base de conhecimento e busca por similaridade
    (pgvector, via B3/R3)."""

    def add_chunk(self, chunk: KbChunk) -> None: ...

    def search_by_embedding(
        self, embedding: Sequence[float], top_k: int
    ) -> Sequence[RetrievalResult]: ...


@runtime_checkable
class EmbeddingModel(Protocol):
    """Gera embeddings localmente (R2), sem chamada de rede nem chave de API."""

    def embed(self, text: str) -> Sequence[float]: ...

    def embed_many(self, texts: Sequence[str]) -> Sequence[Sequence[float]]: ...


@runtime_checkable
class Retriever(Protocol):
    """Busca RAG de ponta a ponta: pergunta → embedding → top-k → threshold (R3)."""

    def retrieve(self, query: str, top_k: int) -> Sequence[RetrievalResult]: ...


@runtime_checkable
class LlmClient(Protocol):
    """Chamada ao modelo (Claude via SDK Anthropic, G2). `messages` e `tools` usam os
    tipos de `application.llm`, não o formato bruto do SDK: o adaptador de G2 traduz
    para/do formato da Anthropic, o resto do código só conhece `LlmMessage`/`LlmResponse`.

    `system` carrega o prefixo estável (política + escopo), separado de `messages`
    porque é exatamente esse texto que o adaptador de G2 marca com `cache_control`
    para o prompt caching funcionar (o SDK da Anthropic trata `system` como um
    parâmetro à parte, não uma mensagem). Acrescentado pelo G1 (#20): o rascunho do
    B0 não previa onde o prefixo estável entraria na chamada.

    Erros vão como `application.llm.LlmError` (e subclasses), nunca a exceção crua do
    SDK: quem chama este port não deve depender de `infrastructure.anthropic`.
    """

    def complete(
        self,
        messages: Sequence[LlmMessage],
        tools: Sequence[ToolSchema],
        *,
        system: str = "",
    ) -> LlmResponse: ...


@runtime_checkable
class ToolExecutor(Protocol):
    """Executa, por nome, uma das 4 ferramentas do agente (G1/G3), validando os
    argumentos que o modelo propôs antes de tocar qualquer caso de uso.

    `session_id` é o canal de identidade CONFIÁVEL da chamada — nunca o `customer_name`
    (ou equivalente) que vier em `arguments`, que o modelo propôs e por isso não prova
    quem está do outro lado da conversa. Acrescentado pela revisão do G1 (#20): sem
    isso, nada impedia um argumento adversarial de agir em nome de outro cliente (mesmo
    risco encontrado e corrigido em B1/#15 e B2/#16). Quem decide a partir disso —
    ignorar/validar um `customer_name` divergente do dono da sessão — é o adaptador
    real de `ToolExecutor` (G3, #5), que injeta a identidade vinda da sessão nos casos
    de uso de B1/B2; este port só garante que `session_id` chega até ele.
    """

    def execute(
        self, session_id: str, name: str, arguments: Mapping[str, object]
    ) -> ToolResult: ...


@runtime_checkable
class ConversationStore(Protocol):
    """Memória mínima da conversa por sessão (G1), para o agente lembrar o próprio
    contexto sem reenviar o histórico inteiro a cada chamada."""

    def append(self, session_id: str, message: LlmMessage) -> None: ...

    def history(self, session_id: str) -> Sequence[LlmMessage]: ...


@runtime_checkable
class EventPublisher(Protocol):
    """Publica um `AgentEvent` de uma sessão para quem está ouvindo (SSE do `/chat` e
    do painel da equipe, H1/H2)."""

    def publish(self, session_id: str, event: AgentEvent) -> None: ...
