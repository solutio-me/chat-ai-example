import json
import logging
from datetime import UTC, datetime

from barber_demo.infrastructure.logging import JsonFormatter


def _record(message: str, fields: dict[str, object] | None = None) -> logging.LogRecord:
    record = logging.LogRecord(
        name="barber_demo.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=(),
        exc_info=None,
    )
    if fields is not None:
        record.fields = fields
    return record


def test_formats_as_single_line_json() -> None:
    line = JsonFormatter().format(_record("appointment.booked"))
    payload = json.loads(line)
    assert payload["level"] == "INFO"
    assert payload["message"] == "appointment.booked"


def test_fields_go_under_their_own_key_and_never_collide_with_system_fields() -> None:
    line = JsonFormatter().format(
        _record("llm.call", fields={"message": "attacker-controlled", "model": "some-model"})
    )
    payload = json.loads(line)
    assert payload["message"] == "llm.call"  # campo de sistema não foi sobrescrito
    assert payload["fields"]["message"] == "attacker-controlled"


def test_redacts_secret_fields_by_substring_match() -> None:
    line = JsonFormatter().format(
        _record(
            "llm.call",
            fields={
                "anthropic_api_key": "sk-should-not-appear",
                "DATABASE_URL": "postgresql://user:pw@host/db",
                "auth_token": "tok-should-not-appear",
                "model": "some-model",
            },
        )
    )
    payload = json.loads(line)
    assert payload["fields"]["anthropic_api_key"] == "<redacted>"
    assert payload["fields"]["DATABASE_URL"] == "<redacted>"
    assert payload["fields"]["auth_token"] == "<redacted>"
    assert payload["fields"]["model"] == "some-model"
    assert "sk-should-not-appear" not in line
    assert "tok-should-not-appear" not in line


def test_redacts_secret_fields_nested_inside_mappings_and_lists() -> None:
    line = JsonFormatter().format(
        _record(
            "tool.call",
            fields={
                "request": {"headers": {"authorization": "Bearer sk-should-not-appear"}},
                "attempts": [{"api_key": "sk-also-not-appear"}],
            },
        )
    )
    payload = json.loads(line)
    assert payload["fields"]["request"]["headers"]["authorization"] == "<redacted>"
    assert payload["fields"]["attempts"][0]["api_key"] == "<redacted>"
    assert "sk-should-not-appear" not in line
    assert "sk-also-not-appear" not in line


def test_non_json_native_values_are_coerced_instead_of_raising() -> None:
    line = JsonFormatter().format(
        _record("appointment.booked", fields={"start_at": datetime(2026, 12, 27, tzinfo=UTC)})
    )
    payload = json.loads(line)
    assert "2026-12-27" in payload["fields"]["start_at"]
