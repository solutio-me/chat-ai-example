"""`ServiceCatalog` (ports.py) em memória, com o catálogo fixo da demo como padrão."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from barber_demo.domain.scheduling.catalog import BARBER_HOUSE_SERVICES
from barber_demo.domain.service import Service


@dataclass(slots=True)
class InMemoryServiceCatalog:
    """Padrão: os 3 serviços da "Barber House Demo" (`BARBER_HOUSE_SERVICES`). B3 vai
    semear o mesmo catálogo no Postgres; até lá, este adaptador serve testes e o resto
    do sistema."""

    services: tuple[Service, ...] = field(default=BARBER_HOUSE_SERVICES)

    def get(self, service_id: str) -> Service | None:
        return next((service for service in self.services if service.id == service_id), None)

    def list_all(self) -> Sequence[Service]:
        return self.services
