"""Catálogo fixo de serviços da "Barber House Demo" (dados fictícios, spec §2)."""

from __future__ import annotations

from datetime import timedelta

from barber_demo.domain.service import Service

HAIRCUT = Service(
    id="haircut", name="Haircut", price_cents=2500, duration=timedelta(minutes=30)
)
BEARD_TRIM = Service(
    id="beard_trim", name="Beard trim", price_cents=1500, duration=timedelta(minutes=20)
)
HAIRCUT_AND_BEARD = Service(
    id="haircut_and_beard",
    name="Haircut + beard trim",
    price_cents=3500,
    duration=timedelta(minutes=45),
)

BARBER_HOUSE_SERVICES: tuple[Service, ...] = (HAIRCUT, BEARD_TRIM, HAIRCUT_AND_BEARD)
"""Os 3 serviços da demo, na ordem em que aparecem na spec. `InMemoryServiceCatalog`
(infra) os usa como padrão; B3 semeia o mesmo catálogo no Postgres."""
