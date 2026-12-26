"""Camada de domínio: entidades, value objects e regras puras.

Não importa nada de `application`, `infrastructure` ou `interfaces` — essa regra é
imposta pelo contrato de camadas do import-linter (`pyproject.toml`) e demonstrada em
`tests/architecture/test_layers.py`.
"""

from barber_demo.domain.appointment import Appointment, AppointmentStatus
from barber_demo.domain.exceptions import (
    DomainError,
    InvalidAppointmentError,
    InvalidHandoffError,
    InvalidKbChunkError,
    InvalidRetrievalResultError,
    InvalidServiceError,
    InvalidSlotError,
)
from barber_demo.domain.handoff import Handoff, HandoffReason, HandoffStatus
from barber_demo.domain.kb_chunk import KbChunk
from barber_demo.domain.retrieval_result import RetrievalResult
from barber_demo.domain.scheduling import BARBER_HOUSE_SERVICES, GRID_STEP, BusinessCalendar
from barber_demo.domain.service import Service
from barber_demo.domain.slot import Slot

__all__ = [
    "BARBER_HOUSE_SERVICES",
    "GRID_STEP",
    "Appointment",
    "AppointmentStatus",
    "BusinessCalendar",
    "DomainError",
    "Handoff",
    "HandoffReason",
    "HandoffStatus",
    "InvalidAppointmentError",
    "InvalidHandoffError",
    "InvalidKbChunkError",
    "InvalidRetrievalResultError",
    "InvalidServiceError",
    "InvalidSlotError",
    "KbChunk",
    "RetrievalResult",
    "Service",
    "Slot",
]
