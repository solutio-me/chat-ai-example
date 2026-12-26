"""Regras de domínio específicas de agendamento: expediente e catálogo fixo.

Depende só de `domain` (entidades genéricas) — nunca de `application` nem
`infrastructure`, igual ao resto de `domain` (contrato de camadas do import-linter).
"""

from barber_demo.domain.scheduling.business_calendar import GRID_STEP, BusinessCalendar
from barber_demo.domain.scheduling.catalog import (
    BARBER_HOUSE_SERVICES,
    BEARD_TRIM,
    HAIRCUT,
    HAIRCUT_AND_BEARD,
)

__all__ = [
    "BARBER_HOUSE_SERVICES",
    "BEARD_TRIM",
    "GRID_STEP",
    "HAIRCUT",
    "HAIRCUT_AND_BEARD",
    "BusinessCalendar",
]
