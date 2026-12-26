"""Intervalo de tempo livre ou ocupado na agenda."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from barber_demo.domain.exceptions import InvalidSlotError


@dataclass(frozen=True, slots=True)
class Slot:
    """Um intervalo `[start_at, end_at)` na agenda, sempre em horário com fuso (`tzinfo`).

    Representa só o intervalo em si: não diz se está livre ou ocupado, nem para quem —
    isso é responsabilidade do caso de uso de agendamento (ticket B1), não do domínio.
    """

    start_at: datetime
    end_at: datetime

    def __post_init__(self) -> None:
        if self.start_at.tzinfo is None or self.end_at.tzinfo is None:
            raise InvalidSlotError("Slot exige datetime com tzinfo (nunca naive)")
        if self.end_at <= self.start_at:
            raise InvalidSlotError(
                f"Slot.end_at ({self.end_at}) deve ser depois de start_at ({self.start_at})"
            )

    def overlaps(self, other: Slot) -> bool:
        """Verdadeiro se este intervalo e `other` têm alguma sobreposição.

        Checagem estrutural de intervalos; a regra de negócio "nunca dois agendamentos
        no mesmo horário" (B1) decide o que fazer quando `overlaps` é verdadeiro.
        """
        return self.start_at < other.end_at and other.start_at < self.end_at
