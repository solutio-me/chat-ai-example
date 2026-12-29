"""`SessionIdentityStore`/`extract_customer_name` (G4): o passo explícito e
determinístico que aprende o nome do cliente, nunca uma inferência do modelo."""

from __future__ import annotations

from barber_demo.interfaces.cli.identity import SessionIdentityStore, extract_customer_name


def test_extract_customer_name_from_section_3_message() -> None:
    # Mensagem exata do fluxo da seção 3 (spec §3, msg 3 / contracts/fixtures/chat/03_book).
    assert extract_customer_name("3 pm, please. My name is Alex Demo.") == "Alex Demo"


def test_extract_customer_name_handles_contraction() -> None:
    assert extract_customer_name("Hi, my name's Sam Staff!") == "Sam Staff"


def test_extract_customer_name_returns_none_without_the_pattern() -> None:
    assert extract_customer_name("Can I book a haircut for tomorrow afternoon?") is None


def test_extract_customer_name_returns_none_for_empty_name() -> None:
    assert extract_customer_name("My name is .") is None


def test_extract_customer_name_from_portuguese_message() -> None:
    """Ticket #44: sem isso, uma conversa em pt-BR nunca teria `customer_name`
    aprendido, e `book_appointment`/`cancel_appointment`/`handoff_to_human`
    recusariam por `customer_name_required` mesmo com o cliente já identificado."""
    assert extract_customer_name("15h, por favor. Meu nome é Alex Demo.") == "Alex Demo"
    assert extract_customer_name("Oi, me chamo Alex Demo.") == "Alex Demo"


def test_extract_customer_name_from_spanish_message() -> None:
    assert extract_customer_name("A las 3, por favor. Mi nombre es Alex Demo.") == "Alex Demo"
    assert extract_customer_name("Hola, me llamo Alex Demo.") == "Alex Demo"


def test_store_remembers_name_for_its_own_session_only() -> None:
    store = SessionIdentityStore()

    store.remember("session-a", "My name is Alex Demo.")

    assert store.customer_name("session-a") == "Alex Demo"
    assert store.customer_name("session-b") == ""


def test_store_never_forgets_a_known_name_on_a_message_without_the_pattern() -> None:
    store = SessionIdentityStore()
    store.remember("session-a", "My name is Alex Demo.")

    store.remember("session-a", "Thanks!")

    assert store.customer_name("session-a") == "Alex Demo"
