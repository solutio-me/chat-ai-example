"""Expediente da barbearia fictícia: regras puras de horário (sem casos de uso)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

GRID_STEP = timedelta(minutes=30)
"""Passo da grade de horários de início usada por `GetFreeSlots` (B1).

Decisão: uma única granularidade de 30 min para todos os serviços, mesmo os de
20 min (barba) ou 45 min (corte + barba) — simplifica a UX ("horários redondos") e o
teste de determinismo; o serviço só precisa caber inteiro antes do fechamento, não
alinhar à própria duração.
"""

_WEEKDAY_HOURS: dict[int, tuple[time, time]] = {
    0: (time(9, 0), time(19, 0)),  # segunda
    1: (time(9, 0), time(19, 0)),  # terça
    2: (time(9, 0), time(19, 0)),  # quarta
    3: (time(9, 0), time(19, 0)),  # quinta
    4: (time(9, 0), time(19, 0)),  # sexta
    5: (time(9, 0), time(15, 0)),  # sábado
    # 6 (domingo) ausente de propósito: fechado o dia inteiro.
}


@dataclass(frozen=True, slots=True)
class BusinessCalendar:
    """Expediente seg-sex 9h-19h, sáb 9h-15h, domingo fechado (spec §2), num fuso fixo.

    `tz` é o `BUSINESS_TZ` do processo (ex.: `America/Phoenix`, sem DST) — todo
    `datetime` aqui é interpretado nesse fuso, nunca no fuso local da máquina.
    """

    tz: ZoneInfo

    def opening_hours(self, local_date: date) -> tuple[time, time] | None:
        """Janela `(abre, fecha)` de `local_date`, ou `None` se fechado (domingo)."""
        return _WEEKDAY_HOURS.get(local_date.weekday())

    def fits_within_hours(self, start: datetime, duration: timedelta) -> bool:
        """Verdadeiro se um serviço de `duration` iniciado em `start` cabe inteiro
        dentro do expediente do dia de `start` (sem cruzar fechamento nem começar
        antes de abrir); falso em dia fechado."""
        local_start = start.astimezone(self.tz)
        hours = self.opening_hours(local_start.date())
        if hours is None:
            return False
        opens_at, closes_at = hours
        opening = datetime.combine(local_start.date(), opens_at, tzinfo=self.tz)
        closing = datetime.combine(local_start.date(), closes_at, tzinfo=self.tz)
        return opening <= local_start and local_start + duration <= closing

    def candidate_slot_starts(self, local_date: date, duration: timedelta) -> list[datetime]:
        """Horários de início possíveis em `local_date` para um serviço de `duration`.

        Grade de `GRID_STEP` em `GRID_STEP` a partir da abertura, parando no primeiro
        passo cuja soma `start + duration` ultrapasse o fechamento. Ordem sempre
        ascendente — base da "ordenação estável" (critério de aceite do B1). Lista
        vazia em dia fechado.
        """
        hours = self.opening_hours(local_date)
        if hours is None:
            return []
        opens_at, closes_at = hours
        closing = datetime.combine(local_date, closes_at, tzinfo=self.tz)
        start = datetime.combine(local_date, opens_at, tzinfo=self.tz)
        starts: list[datetime] = []
        while start + duration <= closing:
            starts.append(start)
            start += GRID_STEP
        return starts
