"""Catálogo de serviços oferecidos pela barbearia fictícia."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from barber_demo.domain.exceptions import InvalidServiceError


@dataclass(frozen=True, slots=True)
class Service:
    """Um serviço de barbearia (corte, barba, corte + barba) com preço e duração fixos.

    `price_cents` usa centavos (inteiro) para nunca arredondar dinheiro em ponto flutuante.
    """

    id: str
    name: str
    price_cents: int
    duration: timedelta

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise InvalidServiceError("Service.id não pode ser vazio")
        if not self.name.strip():
            raise InvalidServiceError("Service.name não pode ser vazio")
        if self.price_cents <= 0:
            raise InvalidServiceError(f"Service.price_cents deve ser positivo: {self.price_cents}")
        if self.duration <= timedelta(0):
            raise InvalidServiceError(f"Service.duration deve ser positiva: {self.duration}")
