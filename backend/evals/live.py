"""Liga o harness de evals (E0) ao agente real (G4/G4b) — ticket E1: `AgentFacade`
sobre `AgentService` de verdade e um `ScenarioReseeder` que recria, no Postgres, o
estado que cada caso precisa a partir do `seed` de `cases.yaml`.

`PostgresScenarioReseeder.reseed` é destrutivo por design (TRUNCATE), como
`make reset-demo` — a diferença é que ele roda a cada caso, não só uma vez. Por isso
`make evals` nunca deve apontar para o Postgres compartilhado do projeto entre
agentes: use um banco isolado e descartável para rodar os evals (o mesmo cuidado do
ticket G4b, #31).
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime
from typing import Any, cast

from barber_demo.application.events import ErrorEvent, TokenEvent
from barber_demo.application.llm import LlmMessage
from barber_demo.domain.appointment import Appointment
from barber_demo.domain.scheduling.catalog import BARBER_HOUSE_SERVICES
from barber_demo.domain.slot import Slot
from barber_demo.interfaces.composition import Composition
from evals.dsl import AgentFacade, AgentTurn, EvalCase, ToolCallRecord

_CREDIT_ERROR_MARKERS = ("credit balance is too low", "insufficient_quota")
"""Pedido do usuário (chief-of-staff, E1 #27, depois do saldo acabar no meio de uma
bateria de evals): a mensagem de erro sem saldo precisa dizer isso explicitamente,
não só `upstream_error` genérico, e sem gastar as 10 chamadas dos 10 casos para
descobrir. `AgentService` (G1) esconde o texto cru da exceção do cliente de
propósito — é a mensagem certa para um CLIENTE no chat real, nunca deveria expor
"credit balance" a ele — então a checagem roda aqui, fora do caminho do cliente, com
1 chamada mínima ANTES dos 10 casos."""


def check_llm_credit(composition: Composition) -> str | None:
    """1 chamada mínima ao modelo, antes de rodar os 10 casos: se a chave não tem
    saldo, devolve uma mensagem explícita em português para o operador — e quem
    chama aborta ANTES dos 10 casos, em vez de deixar cada um falhar (e, com os
    retries de texto vazio do G1, até triplicar as chamadas desperdiçadas) só para
    redescobrir o mesmo problema 10 vezes. Devolve `None` se a chamada funcionou, ou
    se falhou por outro motivo (rede, chave inválida etc.) — esses casos continuam
    sendo reportados caso a caso, como já fazem hoje."""
    try:
        composition.agent_service.llm.complete(
            [LlmMessage(role="user", content="ping")], (), system="ping"
        )
    except Exception as exc:  # noqa: BLE001 - só inspeciona o texto, nunca propaga
        text = str(exc).lower()
        if any(marker in text for marker in _CREDIT_ERROR_MARKERS):
            return (
                "Saldo/crédito da API Anthropic insuficiente — recarregue a conta "
                "antes de rodar os evals. (detalhe: " + str(exc) + ")"
            )
    return None

_DURATION_BY_SERVICE_ID = {service.id: service.duration for service in BARBER_HOUSE_SERVICES}

EVAL_DATABASE_URL_ENV_VAR = "EVAL_DATABASE_URL"
"""Confirmação explícita e SEPARADA de `DATABASE_URL` (revisão do Revisor Python,
ticket E1 #27): `evals/__main__.py::_run_live` só constrói a composição contra esta
variável, nunca contra `DATABASE_URL` direto do `.env` do projeto — então esquecer
de apontar para um banco isolado nunca trunca o Postgres compartilhado por acidente,
só falha cedo com mensagem clara. `PostgresScenarioReseeder.reseed` confere a mesma
variável de novo, como segunda barreira: mesmo chamado fora de `_run_live` (um teste
mal escrito, uma composição montada à mão), ele recusa truncar sem ela."""


class CompositionAgentFacade:
    """`AgentFacade` (evals/dsl.py) real: cada `send()` é um turno de
    `AgentService.respond` (G1) — a mesma chamada que `interfaces/cli/flow.py` usa para
    `make flow`, então a trajetória de ferramentas observada aqui é a mesma que
    qualquer outro consumidor do agente real veria, nunca um comportamento só dos
    evals."""

    def __init__(self, composition: Composition) -> None:
        self._composition = composition

    def send(self, session_id: str, message: str) -> AgentTurn:
        # Mesmo passo EXPLÍCITO e determinístico de `interfaces/cli/flow.py`
        # (`run_flow`), antes de qualquer chamada ao agente: sem isto,
        # `handoff_to_human` sempre falhava com `missing_execution_context` nos
        # evals (ticket E1, #27) — não um bug do prompt nem do modelo, uma peça da
        # composição que faltava ligar aqui.
        self._composition.tool_executor.identity_store.remember(session_id, message)

        text_parts: list[str] = []
        calls_before = len(self._composition.tool_executor.calls)
        for event in self._composition.agent_service.respond(session_id, message):
            if isinstance(event, TokenEvent):
                text_parts.append(event.text)
            elif isinstance(event, ErrorEvent):
                # Vira falha do CASO (run_case já converte toda exceção do facade em
                # CaseOutcome(passed=False, ...)), nunca uma exceção que pararia o
                # resto da rodada — ver docstring de `evals.runner.run_case`.
                raise RuntimeError(f"{event.code}: {event.message}")

        calls = tuple(
            ToolCallRecord(name=call.name, arguments=dict(call.arguments))
            for call in self._composition.tool_executor.calls[calls_before:]
        )
        return AgentTurn(text="".join(text_parts), tool_calls=calls)


class PostgresScenarioReseeder:
    """`ScenarioReseeder` (evals/dsl.py) real: antes de CADA caso, apaga agendamentos,
    handoffs e posse de agendamentos (ticket G4b, #31) do banco e recria só os
    agendamentos de `case.seed["appointments"]` — para cada caso partir sempre do
    mesmo estado inicial, nunca do resíduo do caso anterior."""

    def __init__(self, composition: Composition) -> None:
        self._composition = composition

    def reseed(self, case: EvalCase) -> None:
        if not os.environ.get(EVAL_DATABASE_URL_ENV_VAR):
            raise RuntimeError(
                f"Recusei truncar o banco: {EVAL_DATABASE_URL_ENV_VAR} não está "
                "definida. Isto roda TRUNCATE em appointments/handoffs/"
                "appointment_sessions a CADA caso de eval — só é seguro contra um "
                "Postgres isolado e descartável, nunca contra o compartilhado do "
                f"projeto. Defina {EVAL_DATABASE_URL_ENV_VAR} com a URL desse banco "
                "isolado antes de rodar os evals."
            )
        with self._composition.pool.connection() as conn, conn.cursor() as cur:
            cur.execute("TRUNCATE appointments, handoffs, appointment_sessions")

        appointments = cast("list[Any]", case.seed.get("appointments", []))
        for raw in appointments:
            self._composition.appointment_repo.add(_appointment_from_seed(raw))


def _appointment_from_seed(raw: Any) -> Appointment:
    service_id = raw["service_id"]
    try:
        duration = _DURATION_BY_SERVICE_ID[service_id]
    except KeyError:
        raise ValueError(
            f"cases.yaml semeia um service_id desconhecido: {service_id!r} "
            f"(catálogo real: {sorted(_DURATION_BY_SERVICE_ID)})"
        ) from None
    start_at = datetime.fromisoformat(raw["start_at"])
    return Appointment(
        id=str(uuid.uuid4()),
        customer_name=raw["customer_name"],
        service_id=service_id,
        slot=Slot(start_at=start_at, end_at=start_at + duration),
    )


def build_live_facade_and_reseeder(
    composition: Composition,
) -> tuple[AgentFacade, PostgresScenarioReseeder]:
    """Ponto único de montagem para `evals/__main__.py` — devolve o par que
    `evals.runner.run_and_report` precisa para rodar os 10 casos contra o agente
    real."""
    return CompositionAgentFacade(composition), PostgresScenarioReseeder(composition)
