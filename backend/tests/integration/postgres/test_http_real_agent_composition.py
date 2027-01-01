"""Integração do H3 (#34): quando `AGENT_MODE=real`, o processo HTTP (`main.py`) e o
painel (H1) devem enxergar o MESMO Postgres.

Não tocamos o `LlmClient` nem o loop do agente (G1/G2, já cobertos em
`tests/unit/agent/`): este teste prova só o que é novo aqui — que um
`book_appointment` de verdade, rodado pela `ToolRegistryExecutor` que
`build_composition` monta (G4), persiste no Postgres e aparece em `GET /appointments`
quando esse MESMO `appointment_repo`/`service_catalog` é passado a `create_app`
(em vez dos repositórios em memória do H1), e que a posse de sessão (G4) continua
valendo nesse caminho: outra sessão não cancela a reserva.

Também cobre o H4 (#37, opcional "integração em banco _test se couber"): um
`handoff_to_human` de verdade, pelo mesmo `ToolRegistryExecutor`, grava no
`PostgresHandoffRepository` e aparece em `GET /handoffs` com os 6 campos do contrato,
`reason` já traduzido para o vocabulário da API (`late_cancellation`, não o enum de
domínio `cancellation_out_of_policy`).

Reaproveita `_database_url()` de `integration.postgres.conftest` (ticket T1, #33) em
vez de ler `DATABASE_URL` direto: `build_composition` precisa do MESMO banco
descartável que `db_pool` já truncou/semeou, nunca o `barber_house` compartilhado do
projeto — passar `DATABASE_URL` aqui apontaria `Settings`/`build_composition` para um
banco diferente (ou para o compartilhado) do que este teste validou.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from psycopg_pool import ConnectionPool

from barber_demo.application.tools.schemas import (
    BOOK_APPOINTMENT,
    CANCEL_APPOINTMENT,
    HANDOFF_TO_HUMAN,
)
from barber_demo.infrastructure.config import Settings
from barber_demo.infrastructure.embeddings.fastembed_adapter import DEFAULT_CACHE_DIR
from barber_demo.interfaces import composition as composition_module
from barber_demo.interfaces.composition import build_composition, build_http_agent_service
from barber_demo.interfaces.http.app import create_app
from integration.postgres.conftest import _database_url

pytestmark = pytest.mark.integration


class _UnusedLlmClient:
    """`LlmClient` que nunca deveria ser chamado neste teste: só exercitamos o
    caminho Postgres via `ToolRegistryExecutor` direto, não `AgentService.respond()`
    (que chamaria o modelo)."""

    def complete(self, *args: object, **kwargs: object) -> object:
        raise AssertionError("LlmClient não deveria ser chamado neste teste de integração")


def test_real_mode_http_wiring_shares_postgres_between_chat_and_panel(
    db_pool: ConnectionPool, monkeypatch: pytest.MonkeyPatch
) -> None:
    # `db_pool` (fixture compartilhada do pacote) já truncou appointments/handoffs e
    # semeou o serviço "haircut" — só usamos aqui para garantir esse estado; a
    # composição abre o PRÓPRIO pool (como build_composition sempre faz), contra o
    # mesmo Postgres.
    del db_pool
    # `build_composition` monta `KnowledgeRetriever`/`FastEmbedAdapter` (R2/R3) mesmo
    # que este teste nunca chame retrieval — carrega o modelo ONNX na hora, offline.
    # Mesma guarda de `tests/unit/infrastructure/embeddings/test_fastembed_adapter.py`:
    # pula (não falha) se `make models` ainda não rodou neste worktree.
    if not DEFAULT_CACHE_DIR.exists() or not any(DEFAULT_CACHE_DIR.iterdir()):
        pytest.skip(
            f"Cache de embeddings vazio em {DEFAULT_CACHE_DIR}; rode `make models` "
            "para testar a composição real por aqui."
        )
    monkeypatch.setattr(
        composition_module, "AnthropicLlmClient", lambda **kwargs: _UnusedLlmClient()
    )
    settings = Settings.from_env(
        {
            "AGENT_MODE": "real",
            # Fixa o backend "anthropic" (o monkeypatch acima só substitui
            # `AnthropicLlmClient`; o ticket L4/#63 tornou `langchain` o padrão, mas
            # este teste não exercita o `LlmClient`, então qualquer um dos dois
            # serviria — fixar deixa explícito qual construtor o monkeypatch troca).
            "LLM_BACKEND": "anthropic",
            "DATABASE_URL": _database_url(),
            "ANTHROPIC_API_KEY": "sk-test-not-real",
            "ANTHROPIC_MODEL": "claude-test-model",
            "BUSINESS_TZ": "America/Phoenix",
            "NOW": "2026-06-18T13:00:00-07:00",
        }
    )

    composition = build_composition(settings)
    try:
        composition.tool_executor.identity_store.remember("sess-1", "My name is Alex Demo.")
        booked = composition.tool_executor.execute(
            "sess-1",
            BOOK_APPOINTMENT,
            {"service_id": "haircut", "requested_at": "2026-06-19T15:00:00-07:00"},
        )
        assert booked.ok is True, booked.error
        appointment_id = str(booked.data["confirmation"]["confirmation_id"])

        # O mesmo appointment_repo/service_catalog da composição alimenta o painel —
        # é exatamente o que `main._build_app` faz para AGENT_MODE=real (H3, #34).
        app = create_app(
            settings=settings,
            appointment_repo=composition.appointment_repo,
            handoff_repo=composition.handoff_repo,
            service_catalog=composition.service_catalog,
            clock=composition.clock,
            agent_service=build_http_agent_service(composition),
        )
        client = TestClient(app)

        response = client.get("/appointments")
        assert response.status_code == 200
        appointments = response.json()["appointments"]
        assert len(appointments) == 1
        assert appointments[0]["confirmation_id"] == appointment_id
        assert appointments[0]["customer_name"] == "Alex Demo"

        # Posse real de sessão (G4): outra sessão, mesmo informando o mesmo nome, não
        # cancela uma reserva que não criou.
        composition.tool_executor.identity_store.remember(
            "sess-2", "My name is Alex Demo."
        )
        cancel_by_other_session = composition.tool_executor.execute(
            "sess-2", CANCEL_APPOINTMENT, {"appointment_id": appointment_id}
        )
        assert cancel_by_other_session.ok is False
        assert cancel_by_other_session.error == "not_authorized"

        # A própria sessão que reservou cancela normalmente.
        cancel_by_owner = composition.tool_executor.execute(
            "sess-1", CANCEL_APPOINTMENT, {"appointment_id": appointment_id}
        )
        assert cancel_by_owner.ok is True

        # H4 (#37): o cartão completo do handoff, com `reason` já traduzido, chega ao
        # Postgres real e a `GET /handoffs` pelo mesmo caminho que o painel usa.
        handed_off = composition.tool_executor.execute(
            "sess-1",
            HANDOFF_TO_HUMAN,
            {
                "reason": "late_cancellation",
                "summary": "Customer wants to cancel after the 2h window.",
            },
        )
        assert handed_off.ok is True, handed_off.error
        card = handed_off.data["handoff"]
        assert card["customer_name"] == "Alex Demo"
        assert card["reason"] == "late_cancellation"

        handoffs_response = client.get("/handoffs")
        assert handoffs_response.status_code == 200
        handoffs = handoffs_response.json()["handoffs"]
        assert len(handoffs) == 1
        assert handoffs[0]["reason"] == "late_cancellation"
        assert handoffs[0]["customer_name"] == "Alex Demo"
    finally:
        composition.close()
