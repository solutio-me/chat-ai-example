"""Smoke tests dos ports: um fake mínimo satisfaz o Protocol via duck typing.

`runtime_checkable` só confere que os métodos existem (não a assinatura exata) — o
objetivo aqui é só provar que o shape declarado é implementável, não testar lógica
(não há lógica: é B1/B2/B3/R1-R3/G1-G4 que implementam os adaptadores de verdade).
"""

from collections.abc import Sequence
from datetime import UTC, datetime

from barber_demo.application.events import DoneEvent
from barber_demo.application.llm import LlmMessage, LlmResponse, ToolResult, ToolSchema
from barber_demo.application.ports import (
    AppointmentRepository,
    Clock,
    ConversationStore,
    EmbeddingModel,
    EventPublisher,
    HandoffRepository,
    KnowledgeRepository,
    LlmClient,
    Retriever,
    ServiceCatalog,
    ToolExecutor,
)


class _FakeClock:
    def now(self) -> datetime:
        return datetime(2026, 12, 27, tzinfo=UTC)


class _FakeAppointmentRepository:
    def add(self, appointment: object) -> None: ...
    def get(self, appointment_id: str) -> object | None:
        return None

    def find_overlapping(self, slot: object) -> list[object]:
        return []

    def list_for_customer(self, customer_name: str) -> list[object]:
        return []

    def list_all(self) -> list[object]:
        return []


class _FakeServiceCatalog:
    def get(self, service_id: str) -> object | None:
        return None

    def list_all(self) -> list[object]:
        return []


class _FakeHandoffRepository:
    def add(self, handoff: object) -> None: ...
    def find_open_for_session(self, session_id: str) -> object | None:
        return None

    def list_open(self) -> list[object]:
        return []


class _FakeKnowledgeRepository:
    def add_chunk(self, chunk: object) -> None: ...
    def search_by_embedding(self, embedding: object, top_k: int) -> list[object]:
        return []


class _FakeEmbeddingModel:
    def embed(self, text: str) -> list[float]:
        return [0.0]

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] for _ in texts]


class _FakeRetriever:
    def retrieve(self, query: str, top_k: int) -> list[object]:
        return []


class _FakeLlmClient:
    def complete(
        self, messages: Sequence[LlmMessage], tools: Sequence[ToolSchema]
    ) -> LlmResponse:
        return LlmResponse(text="ok")


class _FakeToolExecutor:
    def execute(self, session_id: str, name: str, arguments: dict[str, object]) -> ToolResult:
        return ToolResult(ok=True)


class _FakeConversationStore:
    def append(self, session_id: str, message: LlmMessage) -> None: ...
    def history(self, session_id: str) -> list[LlmMessage]:
        return []


class _FakeEventPublisher:
    def publish(self, session_id: str, event: object) -> None: ...


def test_fakes_satisfy_their_ports() -> None:
    assert isinstance(_FakeClock(), Clock)
    assert isinstance(_FakeAppointmentRepository(), AppointmentRepository)
    assert isinstance(_FakeServiceCatalog(), ServiceCatalog)
    assert isinstance(_FakeHandoffRepository(), HandoffRepository)
    assert isinstance(_FakeKnowledgeRepository(), KnowledgeRepository)
    assert isinstance(_FakeEmbeddingModel(), EmbeddingModel)
    assert isinstance(_FakeRetriever(), Retriever)
    assert isinstance(_FakeLlmClient(), LlmClient)
    assert isinstance(_FakeToolExecutor(), ToolExecutor)
    assert isinstance(_FakeConversationStore(), ConversationStore)
    assert isinstance(_FakeEventPublisher(), EventPublisher)


def test_object_missing_methods_does_not_satisfy_port() -> None:
    assert not isinstance(object(), Clock)
    assert not isinstance(DoneEvent(), Clock)
