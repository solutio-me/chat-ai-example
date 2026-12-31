"""Testes do classificador determinístico de idioma (ticket #44): sem rede, sem
modelo, sem estado — mesma entrada sempre dá a mesma saída."""

from __future__ import annotations

from barber_demo.domain.i18n.language import detect_language


def test_detects_english() -> None:
    assert detect_language("Hi, could you please tell me tomorrow's schedule?") == "en"


def test_detects_brazilian_portuguese() -> None:
    assert detect_language("Olá, você poderia me dizer o horário de amanhã?") == "pt-BR"


def test_detects_brazilian_portuguese_without_accents() -> None:
    """Mensagens sem acentuação (teclado/autocorretor) ainda devem ser reconhecidas
    pelas grafias sem acento das mesmas palavras."""
    assert detect_language("Entao, voce pode cancelar meu horario de amanha?") == "pt-BR"


def test_detects_spanish() -> None:
    assert detect_language("Hola, ¿usted podría decirme el horario de mañana?") == "es"


def test_spanish_nz_marker_alone_is_enough_for_short_messages() -> None:
    assert detect_language("Mañana a las 3, por favor") == "es"


def test_no_diagnostic_words_is_undetermined() -> None:
    assert detect_language("Jordan Diaz") is None
    assert detect_language("3pm") is None
    assert detect_language("") is None


def test_tie_between_languages_is_undetermined_not_arbitrary() -> None:
    """'gracias' (es) e 'obrigado' (pt-BR) empatados não devem escolher um dos dois
    só porque um deles aparece primeiro na iteração do dicionário."""
    assert detect_language("gracias obrigado") is None


def test_shared_cognates_between_portuguese_and_spanish_do_not_decide_alone() -> None:
    """'cliente', 'confirmar', 'agendar', 'cancelar' e 'reembolso' são grafados
    igual nos dois idiomas — sozinhos, não bastam para decidir entre pt-BR e es."""
    assert detect_language("cliente confirmar agendar cancelar reembolso") is None
