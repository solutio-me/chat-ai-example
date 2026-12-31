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


def test_default_language_is_english() -> None:
    prompt = build_system_prompt(now=_NOW_A, retrieved_context=None)
    assert "Reply language: English" in prompt


def test_language_parameter_selects_the_reply_language() -> None:
    assert "Reply language: Brazilian Portuguese (pt-BR)" in build_system_prompt(
        now=_NOW_A, retrieved_context=None, language="pt-BR"
    )
    assert "Reply language: Spanish (es)" in build_system_prompt(
        now=_NOW_A, retrieved_context=None, language="es"
    )


def test_language_instruction_covers_handoff_summary_too() -> None:
    """QA real (#44): o resumo do handoff chegou em inglês numa execução em
    espanhol — o modelo seguiu o idioma dos exemplos do `POLICY_PREFIX` (sempre em
    inglês) em vez do idioma da conversa. A instrução precisa cobrir explicitamente
    o argumento `summary` de `handoff_to_human`, não só a resposta ao cliente."""
    expected = (
        "This also applies to the summary argument you pass to handoff_to_human: "
        "write it in this same language"
    )
    assert expected in build_system_prompt(now=_NOW_A, retrieved_context=None, language="pt-BR")
    assert expected in build_system_prompt(now=_NOW_A, retrieved_context=None, language="es")
    assert expected in build_system_prompt(now=_NOW_A, retrieved_context=None, language="en")


def test_prefix_is_stable_across_different_languages() -> None:
    """Ticket #44: o idioma vai só no sufixo dinâmico, nunca no `POLICY_PREFIX`
    estável (prompt caching, G2)."""
    prompt_en = build_system_prompt(now=_NOW_A, retrieved_context=None, language="en")
    prompt_pt = build_system_prompt(now=_NOW_A, retrieved_context=None, language="pt-BR")
    prompt_es = build_system_prompt(now=_NOW_A, retrieved_context=None, language="es")

    assert prompt_en[: len(POLICY_PREFIX)] == POLICY_PREFIX
    assert prompt_pt[: len(POLICY_PREFIX)] == POLICY_PREFIX
    assert prompt_es[: len(POLICY_PREFIX)] == POLICY_PREFIX
