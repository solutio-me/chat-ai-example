from datetime import UTC, datetime

from barber_demo.application.agent.prompts import (
    NO_CONTEXT_MARKER,
    POLICY_PREFIX,
    build_system_prompt,
)

_NOW_A = datetime(2026, 6, 18, 13, 0, tzinfo=UTC)
_NOW_B = datetime(2026, 12, 27, 9, 30, tzinfo=UTC)


def test_prefix_is_stable_across_different_now_and_context() -> None:
    """Critério de aceite do G1: o prefixo do prompt não muda entre chamadas."""
    prompt_a = build_system_prompt(now=_NOW_A, retrieved_context="Hours: 9am-7pm.")
    prompt_b = build_system_prompt(now=_NOW_B, retrieved_context=None)

    assert prompt_a.startswith(POLICY_PREFIX)
    assert prompt_b.startswith(POLICY_PREFIX)
    assert prompt_a[: len(POLICY_PREFIX)] == prompt_b[: len(POLICY_PREFIX)]


def test_missing_context_injects_no_context_marker() -> None:
    assert NO_CONTEXT_MARKER in build_system_prompt(now=_NOW_A, retrieved_context=None)
    assert NO_CONTEXT_MARKER in build_system_prompt(now=_NOW_A, retrieved_context="   ")


def test_context_is_included_verbatim_when_present() -> None:
    prompt = build_system_prompt(now=_NOW_A, retrieved_context="Haircut costs $25.")
    assert "Haircut costs $25." in prompt
    assert NO_CONTEXT_MARKER not in prompt


def test_policy_forbids_discounts_and_routes_refunds_to_handoff() -> None:
    assert "discount" in POLICY_PREFIX.lower()
    assert "handoff_to_human" in POLICY_PREFIX
    assert "refund" in POLICY_PREFIX.lower()
