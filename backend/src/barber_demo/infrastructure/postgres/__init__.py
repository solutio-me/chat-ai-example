"""Adaptadores Postgres (B3): implementam, para o Postgres real, os ports de
persistência declarados em `barber_demo.application.ports` (`AppointmentRepository`,
`ServiceCatalog`, `HandoffRepository`) e o runner de migrations/seed que os sustenta.
"""

from __future__ import annotations
