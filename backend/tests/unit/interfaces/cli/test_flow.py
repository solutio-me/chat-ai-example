"""`_has_turn_errors` (ticket G4b, #31): antes, `make flow` sempre saía com `exit 0`
mesmo quando todo turno terminava em `ErrorEvent` (ex.: chave da Anthropic inválida —
`upstream_error`). Esta é a decisão pura por trás do `SystemExit(1)` de `main()`."""

from __future__ import annotations

from barber_demo.application.events import ErrorEvent
from barber_demo.interfaces.cli.flow import TurnOutcome, _has_turn_errors


def _outcome(error: ErrorEvent | None) -> TurnOutcome:
    return TurnOutcome(message="hi", final_text="ok", tool_calls=(), error=error)


def test_no_turns_means_no_errors() -> None:
    assert _has_turn_errors([]) is False


def test_all_turns_without_error_is_false() -> None:
    outcomes = [_outcome(None), _outcome(None)]

    assert _has_turn_errors(outcomes) is False


def test_a_single_failed_turn_is_enough() -> None:
    outcomes = [
        _outcome(None),
        _outcome(ErrorEvent(code="upstream_error", message="O modelo não respondeu.")),
        _outcome(None),
    ]

    assert _has_turn_errors(outcomes) is True


def test_an_internal_error_turn_also_counts() -> None:
    outcomes = [_outcome(ErrorEvent(code="internal_error", message="Something went wrong."))]

    assert _has_turn_errors(outcomes) is True
