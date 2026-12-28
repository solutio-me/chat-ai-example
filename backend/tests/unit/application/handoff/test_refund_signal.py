"""Testes de `mentions_a_refund` (ticket #39): distingue um PEDIDO explícito de
reembolso de uma pergunta sobre a política ou de uma negação — revisão do Revisor
Python, 1ª rodada, depois que um casamento simples pela palavra "refund" também
abria handoff para perguntas que a KB deveria responder."""

from __future__ import annotations

from barber_demo.application.handoff.refund_signal import mentions_a_refund


def test_explicit_refund_request_is_detected() -> None:
    assert mentions_a_refund("Last time was bad. I want a refund.") is True
    assert mentions_a_refund("I WANT MY MONEY BACK for that haircut.") is True
    assert mentions_a_refund("Please give me a refund for my last visit.") is True
    assert mentions_a_refund("Can you issue a refund for my haircut?") is True


def test_policy_question_is_not_a_refund_request() -> None:
    """Achado do Revisor Python: uma pergunta de política é dúvida para a KB/RAG
    responder, não um pedido de transferência para humano."""
    assert mentions_a_refund("What is your refund policy?") is False
    assert mentions_a_refund("Do you offer refunds on haircuts?") is False


def test_negation_is_not_a_refund_request() -> None:
    """Achado do Revisor Python: "no refund needed" não deve abrir handoff."""
    assert mentions_a_refund("No refund needed, just a complaint about the service.") is False
    assert mentions_a_refund("I don't want a refund, just an apology.") is False
    assert mentions_a_refund("I'm not asking for a refund here.") is False


def test_unrelated_text_is_not_a_refund_request() -> None:
    assert mentions_a_refund("Can I book a haircut for tomorrow at 3 pm?") is False
    assert mentions_a_refund("") is False
