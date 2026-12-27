"""Relógio padrão de `create_app` (H1): traduz `Settings.now_override`/`business_tz`
(já lidos e validados por `infrastructure.config`, B0) num `Clock` (port) utilizável
pelas rotas — hoje só `GET /health`. Não é o relógio final do agente (G1-G4 podem
precisar de outra integração), só o suficiente para o painel responder.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from barber_demo.infrastructure.config import Settings


class SettingsClock:
    """`Clock` (port) construído a partir de `Settings`.

    `NOW` fixo (`now_override`) se definido — determinismo para gravação e evals; senão
    o relógio real do sistema. Sempre expresso no fuso `business_tz`.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._tz = ZoneInfo(settings.business_tz)

    def now(self) -> datetime:
        if self._settings.now_override is not None:
            return datetime.fromisoformat(self._settings.now_override).astimezone(self._tz)
        return datetime.now(self._tz)
