"""Logging estruturado em JSON, uma linha por evento, sem segredo nunca no log.

Uso: `logger.info("appointment.booked", extra={"fields": {"appointment_id": "..."}})`.
Qualquer chave cujo nome CONTENHA um termo de `_SECRET_KEY_MARKERS` (em qualquer nível
de aninhamento de `fields`) sai como `<redacted>`.

Limites conhecidos (registrados na revisão do B0, não resolvidos aqui):
- A redação só cobre `fields`. A mensagem de log em si (`record.getMessage()`) e
  `exc_info` NÃO passam por ela — nunca interpole um segredo na mensagem de texto ou
  numa exceção, só em `fields`.
- O casamento é por substring, não por nome exato: uma chave como `"monkey_count"`
  seria redigida só por conter `"key"`. Falso positivo aceito em troca de não deixar
  passar uma variação de nome não prevista (ex.: `apiKey`, `api-key`).
"""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Mapping
from typing import Any

_REDACTED = "<redacted>"
_SECRET_KEY_MARKERS = (
    "key",
    "secret",
    "password",
    "token",
    "authorization",
    "dsn",
    "database_url",
)


def _looks_secret(key: str) -> bool:
    lowered = key.lower()
    return any(marker in lowered for marker in _SECRET_KEY_MARKERS)


def _redact(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: (_REDACTED if _looks_secret(key) else _redact(val)) for key, val in value.items()
        }
    if isinstance(value, list | tuple):
        return [_redact(item) for item in value]
    return value


class JsonFormatter(logging.Formatter):
    """Formata cada `LogRecord` como uma única linha JSON.

    Os campos de `extra={"fields": {...}}` vão sob a chave `"fields"` do JSON, nunca
    misturados nas chaves de sistema (`level`, `logger`, `message`): assim nenhum
    campo customizado pode sobrescrever ou ser confundido com um campo de sistema.
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, Mapping):
            payload["fields"] = _redact(fields)
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: int = logging.INFO) -> None:
    """Configura o logger raiz para emitir JSON estruturado em stdout."""
    handler = logging.StreamHandler(stream=sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
