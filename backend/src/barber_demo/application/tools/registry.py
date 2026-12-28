"""`ToolRegistry`: dispatch das 4 ferramentas por nome, para o agente (G1), o servidor
MCP (M1, opcional) e os evals (E0) chamarem da mesma forma (ticket G3).

Três regras, na ordem do critério de aceite:

1. **Nunca uma exceção escapa** de `call()` — nem um argumento do tipo errado, nem um
   nome de ferramenta desconhecido, nem um bug interno (`except Exception` genérico no
   fim da cadeia). O retorno é sempre um `ToolResult` com `data` legível, inclusive em
   erro.
2. **O modelo nunca é a fronteira de identidade.** Nenhuma das 4 ferramentas lê um nome
   de cliente de `arguments`: `book_appointment` e `cancel_appointment` usam sempre
   `ToolContext.customer_name` (o caso de uso de `cancel_appointment` ainda compara
   contra o dono registrado do agendamento); `handoff_to_human` idem, mais
   `session_id`/`recent_context`. Correção da revisão do Revisor Python: a 1ª versão
   deixava `book_appointment` receber `customer_name` do modelo — um prompt injetado
   podia "batizar" a reserva com o nome de outra pessoa e, como `cancel_appointment`
   compara por nome, usar essa mesma sessão para cancelar um agendamento alheio que já
   existisse sob aquele nome. Quem aprende o nome do cliente na conversa e o fixa em
   `ToolContext.customer_name` (uma vez por sessão, fora de qualquer tool call) é o
   orquestrador (G1/G4), nunca um argumento de ferramenta.
3. **Os resultados mapeiam para o vocabulário do contrato** (`docs/arquitetura-demo.md`
   §4.2 e `application/scheduling/results.py`): `slot_taken`+`alternatives`,
   `needs_staff`+`within_2h`, `queued`+`handoff_id`, etc. As chaves usadas em `data`
   (`"confirmation"`, `"customer_name"`, `"service"`, `"start_at"`...) espelham
   `AppointmentCard`/`HandoffCard` (`docs/api-contract.md` §3) de propósito, para quem
   construir o evento SSE (G1/G4) não precisar traduzir nomes de campo.

Decisão de escopo: este módulo **não** publica `AppointmentEvent`/`HandoffEvent` — B2
(`HandOffToHuman`) já publica o próprio evento de handoff, e fazer o mesmo aqui para
`book_appointment` duplicaria a decisão de quem monta o card da API antes do contrato
SSE estar implementado (G1, ainda não mesclado nesta branch). O `ToolRegistry` só monta
o `ToolResult` com os campos do card; publicar fica para quem já tem o `EventPublisher`
da sessão (G1/G4).

Decisão de escopo: `ToolRegistry` não implementa o `Protocol` `ToolExecutor` de
`application/ports.py` (esse port continua `execute(name, arguments)`, sem contexto de
sessão). G3 depende só de B1/B2, não de G1 (que ainda não está mesclado nesta branch e
que, pela memória do projeto, vai precisar de `session_id` no `ToolExecutor` de
qualquer forma). Adaptar `ToolRegistry.call` ao `ToolExecutor` real é trabalho de
composição do agente (G4, bloqueado por este ticket), não deste módulo.

Correção de segurança (ticket G4, #6 — pedida na revisão do Revisor Python, depois de
a 1ª versão colocar essa checagem na camada de interfaces, no lugar errado da Clean
Architecture): posse de agendamento é regra de APLICAÇÃO, não de composição. Antes de
`cancel_appointment`, se `AppointmentOwnership` já sabe que OUTRA sessão criou aquele
`appointment_id` via `book_appointment`, este módulo recusa com `not_authorized` sem
nem chamar `CancelAppointment.execute` — fecha o mesmo buraco de "sessão nova se
declara com o nome de outro cliente" (ver "Ownership/identidade" na memória do
projeto), desta vez por uma identidade que o cliente não escolhe. Sem registro (ex.:
agendamento semeado fora do chat), o comportamento cai de volta na checagem por nome
que já existia em B1, sem mudança.

Gravar a posse depois de um `book_appointment` bem-sucedido NUNCA pode falhar em
silêncio: se `AppointmentOwnership.record()` levantar, a reserva ficaria "sem dono" e
a checagem acima cairia de volta (fail-open) na checagem por nome para um agendamento
que deveria estar protegido. Por isso, uma falha de `record()` desfaz a reserva na
hora (grava `CANCELLED` direto no repositório, sem passar pela regra das 2h de
`CancelAppointment` — é limpeza interna de uma operação que não terminou, não um
cancelamento pedido pelo cliente) e devolve erro ao modelo, nunca um `Booked` silencioso.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, tzinfo

from barber_demo.application.handoff import HandOffToHuman, handoff_card, mentions_a_refund
from barber_demo.application.llm import ToolResult, ToolSchema
from barber_demo.application.ports import AppointmentOwnership
from barber_demo.application.scheduling import (
    BookAppointment,
    Booked,
    CancelAppointment,
    Cancelled,
    FreeSlotsFound,
    GetFreeSlots,
    InvalidRequest,
    NeedsStaff,
    NotAuthorized,
    NotFound,
    OutsideHours,
    PastTime,
    SlotTaken,
    UnknownService,
)
from barber_demo.application.tools.context import ToolContext
from barber_demo.application.tools.schemas import (
    BOOK_APPOINTMENT,
    CANCEL_APPOINTMENT,
    GET_FREE_SLOTS,
    HANDOFF_TO_HUMAN,
    TOOL_SCHEMAS,
)
from barber_demo.domain.appointment import AppointmentStatus

_logger = logging.getLogger(__name__)

_OWNERSHIP_NOT_AUTHORIZED = ToolResult(
    ok=False,
    error="not_authorized",
    data={
        "error": "not_authorized",
        "message": (
            "This appointment does not belong to the current customer; it cannot be cancelled."
        ),
    },
)
"""Mesmo shape do `not_authorized` que a checagem por nome (abaixo) já devolve — um
cancelamento recusado parece igual ao modelo, não importa qual das duas checagens
(sessão ou nome) recusou."""


def _customer_asked_for_a_refund(recent_context: str) -> bool:
    """Achado do #39: a mesma mensagem do cliente ("Last time was bad. I want a
    refund.") fazia o modelo escolher `reason="refund"` numa execução e
    `reason="complaint"` noutra — mesmo com o eval 6 (E1, #27) já documentando essa
    oscilação como esperada do schema (G3). O painel/selo do handoff variava junto,
    quebrando a regra do projeto de "mesmo resultado visível em 3 execuções". Em vez
    de reforçar ainda mais o prompt (risco já registrado em E1: reforço demais vaza
    para outros casos), a correção é determinística aqui: se o próprio cliente pediu
    reembolso, com todas as letras, `reason` vira sempre "refund", não importa o que
    o modelo escolheu.

    `recent_context` é mecânico (fatiamento do histórico, sem chamada ao modelo —
    ver `interfaces/cli/tool_executor.py::_format_recent_context`), por isso dá para
    decidir `reason` a partir dele sem depender do LLM escolher certo. Só a ÚLTIMA
    linha `user:` conta (nunca `assistant:`, nem uma linha `user:` mais antiga):
    revisão do Revisor Python (#39, 1ª rodada) — olhar todas as linhas `user:` fazia
    uma pergunta de reembolso ANTIGA nesta mesma conversa colorir como "refund" um
    handoff posterior por outro motivo (ex.: reclamação sem reembolso). A resposta
    do agente também pode ecoar a palavra "refund" ao recusar prometer um (ver
    `prompts.py`), o que não deve contar como o cliente pedindo — por isso `role !=
    "user"` já é ignorado antes de chegar aqui. Usa `mentions_a_refund`
    (`application/handoff/refund_signal.py`), a mesma detecção (de PEDIDO explícito,
    não da palavra solta) da rede de segurança do `AgentService` (#39)."""
    last_user_text: str | None = None
    for line in recent_context.splitlines():
        role, _, text = line.partition(": ")
        if role == "user":
            last_user_text = text
    return last_user_text is not None and mentions_a_refund(last_user_text)


_INVALID_REQUEST_MESSAGES: Mapping[str, str] = {
    "customer_name_required": "The customer's name is required to book this appointment.",
    "requested_at_requires_timezone": "requested_at must include a timezone offset.",
    "appointment_id_required": "appointment_id is required.",
    "requester_name_required": (
        "The customer's name is not known yet in this conversation; ask for it before "
        "cancelling an appointment."
    ),
}


class _InvalidToolArguments(Exception):
    """Argumento ausente ou do tipo errado; capturado só dentro de `ToolRegistry.call`,
    nunca escapa dele."""


def _require_str(arguments: Mapping[str, object], key: str) -> str:
    """Só confere o tipo — vazio/espaço é regra de negócio do caso de uso (B1/B2), que
    já devolve um `InvalidRequest`/erro tipado próprio para isso; duplicar a checagem
    aqui divergiria do código (já revisado) que decide a mensagem certa."""
    value = arguments.get(key)
    if not isinstance(value, str):
        raise _InvalidToolArguments(f"'{key}' must be a string.")
    return value


def _parse_date(raw: str) -> date | None:
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _parse_datetime(raw: str, business_tz: tzinfo) -> datetime | None:
    """ISO 8601; sem offset, assume o fuso do negócio — o modelo nem sempre sabe que
    `BUSINESS_TZ` existe, e a demo não aceita hora naive internamente (`Slot`)."""
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=business_tz)
    return parsed


def _invalid_request_message(reason: str) -> str:
    return _INVALID_REQUEST_MESSAGES.get(reason, f"Invalid request: {reason}.")


@dataclass(frozen=True, slots=True)
class ToolRegistry:
    """Único lugar que conhece as 4 ferramentas: `list_tools()` para o LLM/MCP,
    `call()` para executá-las por nome com os argumentos propostos pelo modelo."""

    get_free_slots: GetFreeSlots
    book_appointment: BookAppointment
    cancel_appointment: CancelAppointment
    handoff_to_human: HandOffToHuman
    appointment_ownership: AppointmentOwnership

    def list_tools(self) -> tuple[ToolSchema, ...]:
        return TOOL_SCHEMAS

    def call(
        self, name: str, arguments: Mapping[str, object], *, context: ToolContext
    ) -> ToolResult:
        try:
            if name == GET_FREE_SLOTS:
                return self._call_get_free_slots(arguments)
            if name == BOOK_APPOINTMENT:
                return self._call_book_appointment(arguments, context)
            if name == CANCEL_APPOINTMENT:
                return self._call_cancel_appointment(arguments, context)
            if name == HANDOFF_TO_HUMAN:
                return self._call_handoff_to_human(arguments, context)
            return ToolResult(
                ok=False,
                error="unknown_tool",
                data={"error": "unknown_tool", "message": f"Unknown tool: {name!r}."},
            )
        except _InvalidToolArguments as exc:
            return ToolResult(
                ok=False,
                error="invalid_arguments",
                data={"error": "invalid_arguments", "message": str(exc)},
            )
        except Exception:  # noqa: BLE001 - "retorno sempre legível, nunca exceção"
            return ToolResult(
                ok=False,
                error="internal_error",
                data={
                    "error": "internal_error",
                    "message": "Internal error while running the tool.",
                },
            )

    def _call_get_free_slots(self, arguments: Mapping[str, object]) -> ToolResult:
        raw_date = _require_str(arguments, "date")
        service_id = _require_str(arguments, "service_id")

        requested_date = _parse_date(raw_date)
        if requested_date is None:
            return ToolResult(
                ok=False,
                error="invalid_date",
                data={
                    "error": "invalid_date",
                    "message": "date must be an ISO 8601 date, e.g. 2026-06-19.",
                },
            )

        result = self.get_free_slots.execute(requested_date, service_id)
        if isinstance(result, FreeSlotsFound):
            return ToolResult(
                ok=True,
                data={
                    "service_id": result.service_id,
                    "date": result.date.isoformat(),
                    "slots": [start.strftime("%H:%M") for start in result.slot_starts],
                },
            )
        if isinstance(result, UnknownService):
            return ToolResult(
                ok=False,
                error="unknown_service",
                data={
                    "error": "unknown_service",
                    "message": f"Unknown service_id: {result.service_id!r}.",
                },
            )
        raise AssertionError(f"unexpected GetFreeSlotsResult: {result!r}")

    def _call_book_appointment(
        self, arguments: Mapping[str, object], context: ToolContext
    ) -> ToolResult:
        # Nunca lido de `arguments`: ver a nota de ownership no docstring do módulo —
        # um nome vindo do modelo aqui poderia depois "provar posse" em
        # `cancel_appointment`, que compara por nome.
        customer_name = context.customer_name
        service_id = _require_str(arguments, "service_id")
        raw_requested_at = _require_str(arguments, "requested_at")

        requested_at = _parse_datetime(raw_requested_at, self.book_appointment.calendar.tz)
        if requested_at is None:
            return ToolResult(
                ok=False,
                error="invalid_requested_at",
                data={
                    "error": "invalid_requested_at",
                    "message": (
                        "requested_at must be an ISO 8601 date-time, e.g. "
                        "2026-06-19T15:00:00-07:00."
                    ),
                },
            )

        result = self.book_appointment.execute(
            customer_name=customer_name, service_id=service_id, requested_at=requested_at
        )

        if isinstance(result, Booked):
            appointment = result.appointment
            if not self._record_ownership_or_undo(appointment.id, context.session_id):
                # `record()` falhou: a reserva já foi desfeita (ver
                # `_record_ownership_or_undo`) para nunca ficar "sem dono" e cair de
                # volta, sem querer, na checagem por nome (fail-open).
                return ToolResult(
                    ok=False,
                    error="internal_error",
                    data={
                        "error": "internal_error",
                        "message": "Could not confirm the booking; please try again.",
                    },
                )
            service = self.book_appointment.catalog.get(appointment.service_id)
            # O caso de uso só devolve `Booked` depois de confirmar o serviço no
            # catálogo (ver `BookAppointment.execute`); `None` aqui seria um bug do
            # próprio caso de uso, não uma entrada do modelo.
            assert service is not None
            return ToolResult(
                ok=True,
                data={
                    "status": "booked",
                    "confirmation": {
                        "confirmation_id": appointment.id,
                        "customer_name": appointment.customer_name,
                        "service": service.name,
                        "start_at": appointment.slot.start_at.isoformat(),
                        "end_at": appointment.slot.end_at.isoformat(),
                        "price_usd": service.price_cents // 100,
                        "status": appointment.status.value,
                    },
                },
            )
        if isinstance(result, UnknownService):
            return ToolResult(
                ok=False,
                error="unknown_service",
                data={
                    "error": "unknown_service",
                    "message": f"Unknown service_id: {result.service_id!r}.",
                },
            )
        if isinstance(result, OutsideHours):
            return ToolResult(
                ok=False,
                error="outside_hours",
                data={
                    "error": "outside_hours",
                    "message": (
                        "That time is outside business hours, or the service would not "
                        "finish before closing."
                    ),
                },
            )
        if isinstance(result, PastTime):
            return ToolResult(
                ok=False,
                error="past_time",
                data={"error": "past_time", "message": "That time has already passed."},
            )
        if isinstance(result, SlotTaken):
            return ToolResult(
                ok=False,
                error="slot_taken",
                data={
                    "status": "slot_taken",
                    "alternatives": [start.strftime("%H:%M") for start in result.alternatives],
                    "message": (
                        "That time is already booked. Offer the customer one of the "
                        "alternatives instead of retrying the same time."
                    ),
                },
            )
        if isinstance(result, InvalidRequest):
            return ToolResult(
                ok=False,
                error=result.reason,
                data={
                    "error": result.reason,
                    "message": _invalid_request_message(result.reason),
                },
            )
        raise AssertionError(f"unexpected BookAppointmentResult: {result!r}")

    def _record_ownership_or_undo(self, appointment_id: str, session_id: str) -> bool:
        """Grava quem (`session_id`) de verdade criou este agendamento, para
        `cancel_appointment` poder confiar nisso depois. Se a gravação falhar, desfaz a
        reserva na hora (`CANCELLED` direto no repositório — limpeza interna de uma
        operação que não terminou, não a regra das 2h do cliente) em vez de devolver um
        `Booked` que ficaria "sem dono" e cairia de volta, sem querer, na checagem por
        nome (fail-open) — ver nota de ownership no docstring do módulo. Devolve
        `False` quando a reserva foi desfeita por esse motivo.

        Resíduo conhecido (apontado na 3ª rodada da revisão do Revisor Python, não
        bloqueante): se a PRÓPRIA compensação (o `self.book_appointment.repository.add`
        abaixo) também falhar — ex.: Postgres fora do ar entre o `record()` e esta
        linha — a reserva fica `BOOKED` sem dono, e `cancel_appointment` cai de volta
        na checagem por nome (fail-open) para esse único agendamento. Não há como
        garantir o contrário sem uma transação cobrindo `AppointmentRepository.add()`
        (B3) e `AppointmentOwnership.record()` ao mesmo tempo — exigiria dar a
        `Appointment` (domínio) um `session_id`, ou um Unit-of-Work que o projeto não
        tem; fora de escopo para o tamanho desta demo. Se isso importar além da demo,
        abrir ticket de endurecimento (transação única ou reconciliação periódica)."""
        try:
            self.appointment_ownership.record(appointment_id, session_id)
        except Exception:  # noqa: BLE001 - nunca deixar a reserva sem dono, nunca propagar
            _logger.exception(
                "falha ao gravar o dono do agendamento %s; desfazendo a reserva",
                appointment_id,
            )
            appointment = self.book_appointment.repository.get(appointment_id)
            if appointment is not None:
                self.book_appointment.repository.add(
                    appointment.with_status(AppointmentStatus.CANCELLED)
                )
            return False
        return True

    def _call_cancel_appointment(
        self, arguments: Mapping[str, object], context: ToolContext
    ) -> ToolResult:
        appointment_id = _require_str(arguments, "appointment_id")

        owner_session_id = self.appointment_ownership.session_id_for(appointment_id)
        if owner_session_id is not None and owner_session_id != context.session_id:
            # Quem criou esta reserva via `book_appointment` foi outra sessão — recusa
            # antes mesmo de chamar o caso de uso de B1 (ver nota de ownership no
            # docstring do módulo). Sem registro (`owner_session_id is None`), cai no
            # `cancel_appointment.execute` abaixo, que ainda confere por nome.
            return _OWNERSHIP_NOT_AUTHORIZED

        # Nunca lido de `arguments`: só o nome de sessão injetado prova posse — ver
        # docstring de `ToolContext` e de `CancelAppointment`.
        requester_name = context.customer_name

        result = self.cancel_appointment.execute(
            appointment_id=appointment_id, requester_name=requester_name
        )

        if isinstance(result, Cancelled):
            return ToolResult(
                ok=True,
                data={"status": "cancelled", "appointment_id": result.appointment.id},
            )
        if isinstance(result, NeedsStaff):
            return ToolResult(
                ok=False,
                error="within_2h",
                data={
                    "status": "needs_staff",
                    "reason": "within_2h",
                    "appointment_id": result.appointment.id,
                    "message": (
                        "Less than 2 hours before the appointment: cancellation needs a "
                        "staff decision. Call handoff_to_human instead of cancelling it "
                        "yourself."
                    ),
                },
            )
        if isinstance(result, NotFound):
            return ToolResult(
                ok=False,
                error="not_found",
                data={
                    "error": "not_found",
                    "message": f"No booked appointment found with id {result.appointment_id!r}.",
                },
            )
        if isinstance(result, NotAuthorized):
            return ToolResult(
                ok=False,
                error="not_authorized",
                data={
                    "error": "not_authorized",
                    "message": (
                        "This appointment does not belong to the current customer; it "
                        "cannot be cancelled."
                    ),
                },
            )
        if isinstance(result, InvalidRequest):
            return ToolResult(
                ok=False,
                error=result.reason,
                data={
                    "error": result.reason,
                    "message": _invalid_request_message(result.reason),
                },
            )
        raise AssertionError(f"unexpected CancelAppointmentResult: {result!r}")

    def _call_handoff_to_human(
        self, arguments: Mapping[str, object], context: ToolContext
    ) -> ToolResult:
        reason = _require_str(arguments, "reason")
        summary = _require_str(arguments, "summary")

        if _customer_asked_for_a_refund(context.recent_context):
            reason = "refund"

        if not context.session_id.strip() or not context.customer_name.strip():
            # Erro de quem monta o `ToolContext` (G1/G4), nunca do modelo: `reason` e
            # `summary` são os únicos argumentos que ele controla.
            return ToolResult(
                ok=False,
                error="missing_execution_context",
                data={
                    "error": "missing_execution_context",
                    "message": "Internal error: session identity is missing for this handoff.",
                },
            )

        result = self.handoff_to_human.execute(
            session_id=context.session_id,
            customer_name=context.customer_name,
            recent_context=context.recent_context,
            reason=reason,
            summary=summary,
        )

        if result.ok:
            assert result.handoff is not None
            # Cartão completo aninhado sob "handoff" (mesmo padrão de "confirmation" em
            # `_call_book_appointment`, acima): o contrato (`docs/api-contract.md` §3.2)
            # exige os 6 campos do `HandoffCard`, não só `handoff_id`/`status` — bug do
            # H4 (#37), achado pelo frontend com o agente real (o `ScriptedAgent` do H2
            # nunca passa por aqui, por isso as fixtures golden nunca pegaram isso).
            # `status`/`handoff_id` no nível raiz ficam como estavam, para não quebrar
            # quem já lê essas duas chaves ali (ver `handoff_id` nos testes de G3).
            data: dict[str, object] = {
                "status": "queued",
                "handoff_id": result.handoff.id,
                "handoff": dict(handoff_card(result.handoff)),
            }
            if result.reused:
                data["reused"] = True
            return ToolResult(ok=True, data=data)

        # Com `session_id`/`customer_name` já validados acima, a única forma de
        # `HandOffToHuman.execute` recusar é um `summary` vazio ou curto demais (ver
        # `domain/handoff.py`) — o único dos dois argumentos que o modelo controla.
        return ToolResult(
            ok=False,
            error="empty_summary",
            data={
                "error": "empty_summary",
                "message": (
                    "The summary is empty or too short for the team to act on. Ask the "
                    "customer for more detail and try again."
                ),
            },
        )
