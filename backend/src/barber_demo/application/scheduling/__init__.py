"""Casos de uso de agenda (ticket B1): consultar, marcar e cancelar, sem banco.

Importa de `domain` e dos ports de `application.ports`; nunca de `infrastructure` nem
`interfaces` — contrato de camadas do import-linter (`pyproject.toml`).
"""

from barber_demo.application.scheduling.book_appointment import BookAppointment
from barber_demo.application.scheduling.cancel_appointment import (
    CANCELLATION_WINDOW,
    CancelAppointment,
)
from barber_demo.application.scheduling.get_free_slots import GetFreeSlots
from barber_demo.application.scheduling.results import (
    BookAppointmentResult,
    Booked,
    CancelAppointmentResult,
    Cancelled,
    FreeSlotsFound,
    GetFreeSlotsResult,
    InvalidRequest,
    NeedsStaff,
    NotAuthorized,
    NotFound,
    OutsideHours,
    PastTime,
    SlotTaken,
    UnknownService,
)

__all__ = [
    "CANCELLATION_WINDOW",
    "Booked",
    "BookAppointment",
    "BookAppointmentResult",
    "CancelAppointment",
    "CancelAppointmentResult",
    "Cancelled",
    "FreeSlotsFound",
    "GetFreeSlots",
    "GetFreeSlotsResult",
    "InvalidRequest",
    "NeedsStaff",
    "NotAuthorized",
    "NotFound",
    "OutsideHours",
    "PastTime",
    "SlotTaken",
    "UnknownService",
]
