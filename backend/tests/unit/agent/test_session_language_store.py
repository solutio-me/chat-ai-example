"""Testes do `SessionLanguageStore` (ticket #44): idioma por sessão, atualizado só
por detecção confiante, nunca pelo modelo."""

from __future__ import annotations

from barber_demo.application.agent.language import DEFAULT_LANGUAGE, SessionLanguageStore


def test_unknown_session_defaults_to_english() -> None:
    store = SessionLanguageStore()
    assert store.language("never-seen") == DEFAULT_LANGUAGE == "en"


def test_remember_sets_language_from_a_confident_message() -> None:
    store = SessionLanguageStore()
    store.remember("s1", "Olá, você poderia me dizer o horário de amanhã?")
    assert store.language("s1") == "pt-BR"


def test_ambiguous_followup_does_not_erase_a_known_language() -> None:
    store = SessionLanguageStore()
    store.remember("s1", "Hola, ¿usted tiene horario disponible mañana?")
    store.remember("s1", "3pm")
    assert store.language("s1") == "es"


def test_a_later_confident_message_can_update_the_language() -> None:
    """Diferente da identidade do cliente (nunca sobrescrita), o idioma pode mudar
    se o cliente de fato trocar de idioma de verdade numa mensagem posterior —
    só não é apagado por uma mensagem ambígua (ver teste acima)."""
    store = SessionLanguageStore()
    store.remember("s1", "Olá, você poderia me dizer o horário de amanhã?")
    store.remember("s1", "Hi, could you tell me tomorrow's schedule instead, please?")
    assert store.language("s1") == "en"


def test_sessions_are_independent() -> None:
    store = SessionLanguageStore()
    store.remember("s1", "Olá, você poderia me dizer o horário de amanhã?")
    assert store.language("s2") == DEFAULT_LANGUAGE
