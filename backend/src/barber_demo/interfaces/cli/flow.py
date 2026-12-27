"""`make flow` (ticket G4, #6): roda as mensagens do fluxo da seção 3 da spec contra o
agente real de ponta a ponta — sem HTTP, sem UI, só para provar que a composição
funciona e que a trajetória de ferramentas é estável entre execuções.

Critério de aceite: a mesma sequência de mensagens produz a mesma trajetória de
ferramentas (nome + argumentos) e os mesmos dados no banco em 3 execuções seguidas
(`make reset-demo` entre elas); só o texto livre do agente pode variar.

Uso: `uv run --env-file ../.env python -m barber_demo.interfaces.cli.flow`, ou
`make flow` (`mk/backend.mk`), que já passa o `.env` certo.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass

from barber_demo.application.events import (
    AppointmentEvent,
    DoneEvent,
    ErrorEvent,
    HandoffEvent,
    TokenEvent,
    ToolEvent,
    TypingEvent,
)
from barber_demo.infrastructure.config import Settings, SettingsError
from barber_demo.infrastructure.logging import configure_logging
from barber_demo.interfaces.composition import Composition, CompositionError, build_composition

DEMO_SESSION_ID = "demo-session"
"""Mesmo `session_id` dos fixtures golden do A0 (`contracts/fixtures/chat/`)."""

# As 5 mensagens do cliente no fluxo da seção 3 da spec (a 6ª linha da tabela da spec
# é o painel da equipe mostrando o resumo, não uma mensagem de chat — ver
# `contracts/fixtures/chat/`, que só tem 01, 02, 03, 04, 06). Texto idêntico aos
# fixtures golden, de propósito: é o mesmo roteiro que o vídeo usa.
SECTION_3_MESSAGES: tuple[str, ...] = (
    "Hi! What time do you open on Saturday, and how much is a haircut?",
    "Can I book a haircut for tomorrow afternoon?",
    "3 pm, please. My name is Alex Demo.",
    "Last time was bad. I want a refund.",
    "Thanks!",
)


@dataclass(frozen=True, slots=True)
class TurnOutcome:
    """O que aconteceu numa mensagem do fluxo, para `run_flow` imprimir e para um
    teste futuro (E1) poder afirmar sobre a trajetória sem reler stdout."""

    message: str
    final_text: str
    tool_calls: tuple[tuple[str, dict[str, object]], ...]
    error: ErrorEvent | None


def run_turn(composition: Composition, session_id: str, message: str) -> TurnOutcome:
    """Manda uma mensagem ao agente real e devolve o que aconteceu nesse turno.

    O nome e os argumentos de cada ferramenta chamada vêm de `tool_executor.calls`
    (G4), nunca do `ToolEvent` do contrato SSE — esse nunca carrega argumentos, de
    propósito (privacidade do painel); aqui, numa CLI só para quem já tem a chave e
    roda localmente, imprimir o argumento completo é o que o critério de aceite pede.
    """
    calls_before = len(composition.tool_executor.calls)

    final_text_parts: list[str] = []
    error: ErrorEvent | None = None
    for event in composition.agent_service.respond(session_id, message):
        if isinstance(event, TypingEvent):
            continue
        elif isinstance(event, TokenEvent):
            final_text_parts.append(event.text)
        elif isinstance(event, ToolEvent):
            print(f"    tool {event.name}: {event.status}")
        elif isinstance(event, AppointmentEvent):
            print(f"    appointment: {json.dumps(event.card, ensure_ascii=False, sort_keys=True)}")
        elif isinstance(event, HandoffEvent):
            print(f"    handoff: {json.dumps(event.card, ensure_ascii=False, sort_keys=True)}")
        elif isinstance(event, DoneEvent):
            continue
        elif isinstance(event, ErrorEvent):
            error = event
            print(f"    ERROR [{event.code}]: {event.message}")

    tool_calls = tuple(
        (call.name, dict(call.arguments))
        for call in composition.tool_executor.calls[calls_before:]
    )
    return TurnOutcome(
        message=message,
        final_text="".join(final_text_parts),
        tool_calls=tool_calls,
        error=error,
    )


def run_flow(
    composition: Composition,
    *,
    session_id: str = DEMO_SESSION_ID,
    messages: tuple[str, ...] = SECTION_3_MESSAGES,
) -> list[TurnOutcome]:
    """Roda `messages` em sequência na mesma sessão, imprimindo a trajetória de cada
    turno, e ao final o estado gravado no banco (agendamentos, handoffs)."""
    outcomes: list[TurnOutcome] = []
    for index, message in enumerate(messages, start=1):
        print(f"[{index}] customer: {message}")
        # Passo EXPLÍCITO e determinístico (nunca o modelo): aprende o nome do
        # cliente a partir do texto cru ANTES de qualquer tool call deste turno.
        # Ver `interfaces/cli/identity.py`.
        composition.tool_executor.identity_store.remember(session_id, message)

        outcome = run_turn(composition, session_id, message)
        outcomes.append(outcome)
        for name, arguments in outcome.tool_calls:
            print(f"    called {name}({json.dumps(arguments, ensure_ascii=False, sort_keys=True)})")
        print(f"    agent: {outcome.final_text}")

    _print_final_state(composition)
    return outcomes


def _print_final_state(composition: Composition) -> None:
    print("\n--- final state (database) ---")
    appointments = composition.appointment_repo.list_all()
    print(f"appointments ({len(appointments)}):")
    for appointment in appointments:
        print(
            f"  {appointment.id} {appointment.customer_name!r} {appointment.service_id} "
            f"{appointment.slot.start_at.isoformat()} status={appointment.status.value}"
        )

    handoffs = composition.handoff_repo.list_open()
    print(f"open handoffs ({len(handoffs)}):")
    for handoff in handoffs:
        print(
            f"  {handoff.id} {handoff.customer_name!r} reason={handoff.reason.value} "
            f"summary={handoff.summary!r}"
        )


def _has_turn_errors(outcomes: list[TurnOutcome]) -> bool:
    """Se algum turno terminou em `ErrorEvent` (ticket G4b, #31): antes, `main()`
    ignorava isso e sempre saía com `exit 0`, mesmo quando, por exemplo, a chave da
    Anthropic era inválida e todo turno terminava em `upstream_error` — um `make flow`
    que "passa" sem rodar nada."""
    return any(outcome.error is not None for outcome in outcomes)


def main() -> None:
    configure_logging()
    try:
        settings = Settings.from_env()
    except SettingsError as exc:
        # Nunca stack trace para um erro de configuração — mensagem e sai.
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from None

    try:
        composition = build_composition(settings)
    except CompositionError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from None

    try:
        outcomes = run_flow(composition)
    finally:
        composition.close()

    if _has_turn_errors(outcomes):
        print(
            "Um ou mais turnos terminaram em erro (ver ERROR acima); verifique a "
            "configuração do modelo e tente novamente.",
            file=sys.stderr,
        )
        raise SystemExit(1)


if __name__ == "__main__":
    main()
