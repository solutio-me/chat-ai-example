"""Caso de uso: transferir a conversa para uma pessoa da equipe, com resumo.

`customer_name` e `recent_context` são injetados pelo sistema a partir da sessão, nunca
lidos de argumentos que o modelo escolheu (ver docstring de `Handoff`): é o chamador
(G3, fora deste ticket) quem busca esses dois na sessão antes de invocar `execute`,
separado dos argumentos (`reason`, `summary`) que o modelo de fato controla. Assim o
painel sempre mostra "cliente, pedido, contexto" coerentes mesmo que o modelo erre ou
omita o resumo.

Idempotência por `session_id` (revisão do #16), não por `customer_name`: nome de
cliente é texto livre que duas sessões diferentes podem compartilhar, e deduplicar por
ele vazaria resumo/contexto de uma conversa para o pedido de outra pessoa.

`execute` nunca deixa `InvalidHandoffError` escapar: toda validação de fronteira
(`session_id`/`customer_name` vazios, resumo vazio ou curto demais) volta como
`HandOffToHumanResult(ok=False, error=...)`, não como exceção — mesmo padrão adotado
em B1 para erro de entrada do usuário/modelo.

`id_generator` é injetável (ticket H2, #7) pelo mesmo motivo do `BookAppointment` (B1):
o `ScriptedAgent` precisa de "mesma entrada, mesma saída" (ids sequenciais, não UUID
aleatório) para bater byte a byte com os fixtures golden de `contracts/fixtures/chat/`.
Default preserva o comportamento anterior (uuid4) para quem não passar nada.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from barber_demo.application.events import HandoffEvent
from barber_demo.application.ports import Clock, EventPublisher, HandoffRepository
from barber_demo.domain.exceptions import InvalidHandoffError
from barber_demo.domain.handoff import Handoff, HandoffReason, HandoffStatus


def _random_handoff_id() -> str:
    return f"ho_{uuid4().hex[:8]}"


# O contrato A0 (`docs/api-contract.md` §3.2) só conhece o status `"queued"` para o
# `HandoffCard` — o domínio (B0) usa `open`/`resolved` para a regra de duplicata (B2),
# um vocabulário interno que nunca atravessa a API. `RESOLVED` ainda não tem card
# definido no contrato; usamos o valor do domínio como fallback razoável até existir um.
_CARD_STATUS: Mapping[HandoffStatus, str] = {HandoffStatus.OPEN: "queued"}

# Mesma tradução de `interfaces/http/dto.py` (`_REASON_TO_API`, GET /handoffs): os
# valores do enum de domínio (`cancellation_out_of_policy`, `other`) não são os do
# contrato (`late_cancellation`, `out_of_scope`). Até o H4 (#37), `handoff_card` usava
# `handoff.reason.value` cru aqui — o card ao vivo publicado para `/events` saía errado
# para esses dois motivos (REFUND/COMPLAINT coincidem por acaso, por isso o bug não
# aparecia nos fluxos de reembolso/reclamação da demo). Duplicado em vez de importado de
# `dto.py` porque `interfaces` depende de `application`, nunca o contrário.
_CARD_REASON: Mapping[HandoffReason, str] = {
    HandoffReason.REFUND: "refund",
    HandoffReason.COMPLAINT: "complaint",
    HandoffReason.CANCELLATION_OUT_OF_POLICY: "late_cancellation",
    HandoffReason.OTHER: "out_of_scope",
}

# Alias texto-livre → categoria normalizada. Qualquer coisa fora daqui vira `OTHER`,
# mas o texto original do modelo nunca é descartado: fica em `Handoff.reason_raw`.
_REASON_ALIASES: Mapping[str, HandoffReason] = {
    "refund": HandoffReason.REFUND,
    "reembolso": HandoffReason.REFUND,
    "complaint": HandoffReason.COMPLAINT,
    "reclamacao": HandoffReason.COMPLAINT,
    "reclamação": HandoffReason.COMPLAINT,
    "cancellation_out_of_policy": HandoffReason.CANCELLATION_OUT_OF_POLICY,
    "cancellation_policy": HandoffReason.CANCELLATION_OUT_OF_POLICY,
    "late_cancellation": HandoffReason.CANCELLATION_OUT_OF_POLICY,
    "cancelamento_fora_da_politica": HandoffReason.CANCELLATION_OUT_OF_POLICY,
    "other": HandoffReason.OTHER,
}


def _normalize_reason(raw: str) -> HandoffReason:
    key = raw.strip().lower().replace(" ", "_")
    return _REASON_ALIASES.get(key, HandoffReason.OTHER)


def handoff_card(handoff: Handoff) -> Mapping[str, Any]:
    """Monta o `HandoffCard` do contrato A0 (`docs/api-contract.md` §3.2).

    Só os campos do contrato congelado: `context` e `reason_raw` ficam fora do card —
    são detalhe interno do registro, não do payload que atravessa a API.
    """
    return {
        "handoff_id": handoff.id,
        "customer_name": handoff.customer_name,
        "reason": _CARD_REASON.get(handoff.reason, handoff.reason.value),
        "summary": handoff.summary,
        "created_at": handoff.created_at.isoformat(),
        "status": _CARD_STATUS.get(handoff.status, handoff.status.value),
    }


@dataclass(frozen=True, slots=True)
class HandOffToHumanResult:
    """Resultado de `HandOffToHuman.execute`. Nunca uma exceção de domínio: `ok=False`
    com `error` legível no lugar, para quem chama (G3) devolver isso ao modelo/usuário
    sem precisar capturar `InvalidHandoffError`."""

    ok: bool
    handoff: Handoff | None = None
    reused: bool = False
    """`True` quando a sessão já tinha um handoff aberto e nenhum novo foi criado."""
    error: str | None = None


class HandOffToHuman:
    """Grava um pedido de transferência e publica o evento `handoff` para o painel."""

    def __init__(
        self,
        repository: HandoffRepository,
        publisher: EventPublisher,
        clock: Clock,
        id_generator: Callable[[], str] = _random_handoff_id,
    ) -> None:
        self._repository = repository
        self._publisher = publisher
        self._clock = clock
        self._id_generator = id_generator

    def execute(
        self,
        *,
        session_id: str,
        customer_name: str,
        recent_context: str,
        reason: str,
        summary: str,
    ) -> HandOffToHumanResult:
        if not session_id.strip():
            return HandOffToHumanResult(ok=False, error="session_id não pode ser vazio")
        if not customer_name.strip():
            return HandOffToHumanResult(ok=False, error="customer_name não pode ser vazio")

        existing = self._repository.find_open_for_session(session_id)
        if existing is not None:
            return HandOffToHumanResult(ok=True, handoff=existing, reused=True)

        try:
            handoff = Handoff(
                id=self._id_generator(),
                session_id=session_id,
                customer_name=customer_name,
                reason=_normalize_reason(reason),
                reason_raw=reason,
                summary=summary,
                context=recent_context,
                created_at=self._clock.now(),
            )
        except InvalidHandoffError as exc:
            return HandOffToHumanResult(ok=False, error=str(exc))

        self._repository.add(handoff)
        self._publisher.publish(session_id, HandoffEvent(card=handoff_card(handoff)))
        return HandOffToHumanResult(ok=True, handoff=handoff, reused=False)
