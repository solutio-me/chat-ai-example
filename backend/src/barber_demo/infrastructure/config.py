"""Configuração do backend lida do ambiente (`.env`, nunca do código-fonte).

`.env` e seu exemplo (`.env.example`) são do ticket D1 (infra); este módulo só sabe
ler as variáveis já definidas no escopo do B0 e nunca expor segredo em log ou repr.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_REDACTED = "<redacted>"
_UNSET = "<unset>"
_VALID_AGENT_MODES = frozenset({"scripted", "real"})
_VALID_BOOLS = {
    "1": True,
    "true": True,
    "yes": True,
    "on": True,
    "0": False,
    "false": False,
    "no": False,
    "off": False,
}


class SettingsError(Exception):
    """Uma ou mais variáveis de ambiente têm valor inválido.

    A mensagem nomeia as variáveis inválidas, nunca o valor de uma variável secreta
    (`ANTHROPIC_API_KEY`, `DATABASE_URL`), mesmo quando a variável inválida é outra.
    """


def _redact(value: str | None) -> str:
    return _REDACTED if value else _UNSET


def _parse_bool(variable: str, value: str, errors: list[str]) -> bool:
    parsed = _VALID_BOOLS.get(value.strip().lower())
    if parsed is None:
        errors.append(f"{variable}={value!r} (esperado true/false)")
        return False
    return parsed


def _parse_agent_mode(value: str, errors: list[str]) -> str:
    normalized = value.strip().lower()
    if normalized not in _VALID_AGENT_MODES:
        errors.append(f"AGENT_MODE={value!r} (esperado um de {sorted(_VALID_AGENT_MODES)})")
    return normalized


def _parse_business_tz(value: str, errors: list[str]) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        errors.append(f"BUSINESS_TZ={value!r} (esperado um fuso IANA, ex.: 'America/Sao_Paulo')")
    return value


def _parse_now_override(value: str | None, errors: list[str]) -> str | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        errors.append(f"NOW={value!r} (esperado ISO 8601, ex.: '2026-12-27T15:00:00+00:00')")
        return value
    if parsed.tzinfo is None:
        errors.append(f"NOW={value!r} (exige fuso horário explícito, nunca naive)")
    return value


def _parse_cors_allow_origins(value: str) -> tuple[str, ...]:
    """Lista de origens liberada só para desenvolvimento (`flutter run` em outra porta).

    Vazia por padrão: em gravação/produção o Flutter é servido pela mesma origem (H1),
    então não há CORS a configurar. Nenhuma validação de formato aqui — uma origem mal
    escrita só significa que aquela origem específica não funciona, não é um erro fatal
    de configuração do processo.
    """
    return tuple(origin.strip() for origin in value.split(",") if origin.strip())


@dataclass(frozen=True, slots=True)
class Settings:
    """Configuração do processo, lida uma vez em `Settings.from_env()`.

    - `now_override`: ISO 8601 com fuso; quando presente, fixa "agora" para evals e
      gravação estável (regra das 2h, "tomorrow afternoon"). Ausente → relógio real.
    - `business_tz`: fuso IANA da barbearia fictícia, para interpretar "tomorrow afternoon".
    - `agent_mode`: "scripted" (fluxo roteirizado) ou "real" (agente de verdade).
    - `use_mcp`: liga o wrapper MCP fino (opcional) sobre as ferramentas.
    - `cors_allow_origins`: origens liberadas para CORS, só em desenvolvimento (H1).
    """

    business_tz: str = "UTC"
    now_override: str | None = None
    database_url: str | None = None
    anthropic_api_key: str | None = None
    anthropic_model: str = ""
    agent_mode: str = "scripted"
    use_mcp: bool = False
    cors_allow_origins: tuple[str, ...] = ()

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        """Lê e valida a configuração de `env` (por padrão, `os.environ`).

        Levanta `SettingsError` listando toda variável inválida de uma vez (nunca o
        valor de `ANTHROPIC_API_KEY` ou `DATABASE_URL`, mesmo se OUTRA variável falhar).
        """
        source = env if env is not None else os.environ
        errors: list[str] = []

        business_tz = _parse_business_tz(source.get("BUSINESS_TZ", "UTC"), errors)
        now_override = _parse_now_override(source.get("NOW") or None, errors)
        agent_mode = _parse_agent_mode(source.get("AGENT_MODE", "scripted"), errors)
        use_mcp = _parse_bool("USE_MCP", source.get("USE_MCP", "false"), errors)
        cors_allow_origins = _parse_cors_allow_origins(source.get("CORS_ALLOW_ORIGINS", ""))

        if errors:
            raise SettingsError("Configuração inválida: " + "; ".join(errors))

        return cls(
            business_tz=business_tz,
            now_override=now_override,
            database_url=source.get("DATABASE_URL") or None,
            anthropic_api_key=source.get("ANTHROPIC_API_KEY") or None,
            anthropic_model=source.get("ANTHROPIC_MODEL", ""),
            agent_mode=agent_mode,
            use_mcp=use_mcp,
            cors_allow_origins=cors_allow_origins,
        )

    def redacted(self) -> dict[str, str]:
        """Forma segura para log/depuração: segredos sempre substituídos."""
        return {
            "business_tz": self.business_tz,
            "now_override": self.now_override or _UNSET,
            "database_url": _redact(self.database_url),
            "anthropic_api_key": _redact(self.anthropic_api_key),
            "anthropic_model": self.anthropic_model or _UNSET,
            "agent_mode": self.agent_mode,
            "use_mcp": str(self.use_mcp),
            "cors_allow_origins": ",".join(self.cors_allow_origins) or _UNSET,
        }

    def __repr__(self) -> str:  # nunca deixar repr() vazar segredo em log acidental
        fields = ", ".join(f"{key}={value!r}" for key, value in self.redacted().items())
        return f"Settings({fields})"
