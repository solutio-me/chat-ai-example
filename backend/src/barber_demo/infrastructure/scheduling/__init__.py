"""Adaptadores de agenda sem framework: catálogo e repositório em memória (ticket B1).

Implementam os ports de `application.ports` para testes e para o resto do sistema
funcionar antes do B3 trocar `InMemoryAppointmentRepository` pelo Postgres de verdade.
"""

from barber_demo.infrastructure.scheduling.in_memory_appointment_repository import (
    InMemoryAppointmentRepository,
)
from barber_demo.infrastructure.scheduling.in_memory_service_catalog import (
    InMemoryServiceCatalog,
)

__all__ = ["InMemoryAppointmentRepository", "InMemoryServiceCatalog"]
