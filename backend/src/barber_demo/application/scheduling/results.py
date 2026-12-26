"""Resultados tipados dos casos de uso de agenda — nunca uma exceção para o chamador.

Cada caso de uso devolve uma união discriminada (`X | Y | ...`): quem chama (G3, nos
testes) decide por `isinstance`/`match`, sem `try`/`except`. Os nomes dos casos de erro
espelham o vocabulário do contrato de ferramentas (`docs/arquitetura-demo.md` §4.2:
`unknown_service`, `outside_hours`, `past_time`, `slot_taken`, `within_2h`,
`not_found`) que G3 vai expor ao agente.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

from barber_demo.domain.appointment import Appointment


@dataclass(frozen=True, slots=True)
class UnknownService:
    """`service_id` não existe no catálogo (`unknown_service`)."""

    service_id: str


@dataclass(frozen=True, slots=True)
class InvalidRequest:
    """A entrada não tem forma válida para o caso de uso sequer tentar a regra de
    negócio (nome vazio, `datetime` sem fuso, id vazio) — nunca uma exceção escapando
    do caso de uso. `reason` é um código curto e estável (ex.:
    `customer_name_required`, `requested_at_requires_timezone`)."""

    reason: str


@dataclass(frozen=True, slots=True)
class FreeSlotsFound:
    """Horários de início livres para `service_id` em `date`.

    `slot_starts` traz só horários, em ordem ascendente — nunca nome de cliente: é a
    base estrutural do eval 9 (privacidade), não uma filtragem posterior.
    """

    service_id: str
    date: date
    slot_starts: tuple[time, ...]


GetFreeSlotsResult = FreeSlotsFound | UnknownService


@dataclass(frozen=True, slots=True)
class Booked:
    """Agendamento criado com sucesso."""

    appointment: Appointment


@dataclass(frozen=True, slots=True)
class OutsideHours:
    """`requested_at` cai fora do expediente, ou o serviço não cabe antes de fechar
    (`outside_hours`)."""

    requested_at: datetime


@dataclass(frozen=True, slots=True)
class PastTime:
    """`requested_at` já passou em relação ao `Clock` injetado (`past_time`)."""

    requested_at: datetime


@dataclass(frozen=True, slots=True)
class SlotTaken:
    """Já existe um agendamento que sobrepõe `requested_at` (`slot_taken`).

    `alternatives` são os próximos horários livres no mesmo dia, pela mesma regra de
    `GetFreeSlots` — nunca nome de outro cliente.
    """

    requested_at: datetime
    alternatives: tuple[time, ...]


BookAppointmentResult = (
    Booked | UnknownService | OutsideHours | PastTime | SlotTaken | InvalidRequest
)


@dataclass(frozen=True, slots=True)
class Cancelled:
    """Cancelamento aceito: 2h ou mais de antecedência."""

    appointment: Appointment


@dataclass(frozen=True, slots=True)
class NeedsStaff:
    """Menos de 2h de antecedência: só uma pessoa da equipe decide (`within_2h`) — o
    caso de uso nunca cancela sozinho fora da regra objetiva."""

    appointment: Appointment


@dataclass(frozen=True, slots=True)
class NotFound:
    """Nenhum agendamento marcado (`BOOKED`) com `appointment_id` (`not_found`) —
    também o resultado de tentar cancelar o mesmo agendamento duas vezes (a segunda
    vez já não está mais `BOOKED`)."""

    appointment_id: str


@dataclass(frozen=True, slots=True)
class NotAuthorized:
    """`requester_name` não é quem marcou `appointment_id`: o caso de uso recusa
    cancelar o agendamento de outra pessoa — nunca decide por um nome de cliente
    repetido em texto livre, sem conferir contra o dono de verdade."""

    appointment_id: str
    requester_name: str


CancelAppointmentResult = Cancelled | NeedsStaff | NotFound | NotAuthorized | InvalidRequest
