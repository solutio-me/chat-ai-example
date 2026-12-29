"""Detecção determinística do idioma de uma mensagem do cliente (ticket #44).

Decisão do usuário registrada no ticket: o idioma de resposta é decidido por um passo
dedicado, leve e separado do agente principal, ANTES dele — um classificador em
código, não uma chamada ao modelo. Escolha deliberada: uma chamada ao Anthropic
reintroduziria não-determinismo (o mesmo problema que já levou os evals a afirmar
comportamento, nunca texto exato — ver `application/agent/prompts.py`) e consumiria
cota de chamadas reais por turno, sem necessidade, já que só 3 idiomas precisam ser
distinguidos (en, pt-BR, es).

Heurística por contagem de palavras/caracteres diagnósticos, sem nenhuma biblioteca
externa nem rede: português e espanhol são linguisticamente próximos (muitos cognatos
idênticos — "cliente", "confirmar", "agendar", "cancelar", "reembolso" — que não
ajudam a distingui-los), então as listas abaixo evitam de propósito qualquer palavra
que apareça igual nos dois idiomas, preferindo palavras função e grafias que só
existem num deles (ex.: "não"/"então" só em pt-BR; "usted"/"entonces" só em es).
Caracteres fortemente diagnósticos (ã/õ para pt-BR, ñ/¿/¡ para es) somam pontos extra,
úteis em mensagens curtas onde poucas palavras-função aparecem.

Limitação aceita, não resolvida: uma mensagem muito curta ou sem nenhuma palavra das
listas (ex.: "3pm", "ok", um nome próprio) não tem como ser classificada com
confiança — `detect_language` devolve `None` nesse caso, e quem usa este módulo
(`SessionLanguageStore`, `application/agent/language.py`) mantém o idioma já
conhecido da sessão (ou o padrão `en`) em vez de trocar de idioma por uma mensagem
ambígua. Gírias, erros ortográficos fora das listas, ou uma mensagem que mistura
idiomas também podem não ser detectados com confiança — aceitável para o escopo da
demo (critério de aceite do ticket é o agente responder no idioma certo ao longo de
uma conversa, não classificar toda mensagem isolada corretamente).
"""

from __future__ import annotations

import re
from typing import Final, Literal

SupportedLanguage = Literal["en", "pt-BR", "es"]

_WORD_PATTERN: Final = re.compile(r"[^\W\d_]+", re.UNICODE)

# Cada lista evita de propósito cognatos idênticos entre pt-BR e es (ver docstring
# do módulo) — só palavras/grafias que existem num idioma e não no outro.
_PT_MARKERS: Final[frozenset[str]] = frozenset(
    {
        "você",
        "voce",
        "vocês",
        "voces",
        "não",
        "nao",
        "então",
        "entao",
        "obrigado",
        "obrigada",
        "também",
        "tambem",
        "amanhã",
        "amanha",
        "isso",
        "aquilo",
        "muito",
        "poderia",
        "gostaria",
        "preciso",
        "quero",
        "horário",
        "reclamação",
        "reclamacao",
        "atendimento",
        "agendamento",
        "ajuda",
        "sim",
        "olá",
        "ola",
        "oi",
        "quando",
        "onde",
        "estão",
        "estao",
        "são",
        "sao",
        "agradeço",
        "agradeco",
        "porém",
        "porem",
        "aí",
        "obrigadão",
    }
)

_ES_MARKERS: Final[frozenset[str]] = frozenset(
    {
        "usted",
        "ustedes",
        "gracias",
        "entonces",
        "eso",
        "aquello",
        "cuánto",
        "cuanto",
        "cuándo",
        "cuando",
        "cuál",
        "cual",
        "dónde",
        "donde",
        "cómo",
        "mañana",
        "hola",
        "señor",
        "señora",
        "día",
        "necesito",
        "quiero",
        "puedo",
        "podría",
        "podria",
        "quisiera",
        "queja",
        "reclamo",
        "cita",
        "atención",
        "atencion",
        "así",
        "asi",
        "pero",
        "muy",
        "mucho",
        "ahora",
    }
)

_EN_MARKERS: Final[frozenset[str]] = frozenset(
    {
        "the",
        "you",
        "your",
        "please",
        "thanks",
        "thank",
        "is",
        "are",
        "not",
        "then",
        "that",
        "great",
        "when",
        "which",
        "where",
        "how",
        "already",
        "also",
        "until",
        "much",
        "can",
        "could",
        "would",
        "want",
        "need",
        "needed",
        "tomorrow",
        "today",
        "schedule",
        "cancel",
        "refund",
        "complaint",
        "appointment",
        "hello",
        "hi",
        "yes",
        "sure",
        "sorry",
        "book",
        "booking",
        "help",
        "available",
        "slot",
        "confirm",
    }
)

_MARKERS_BY_LANGUAGE: Final[dict[SupportedLanguage, frozenset[str]]] = {
    "pt-BR": _PT_MARKERS,
    "es": _ES_MARKERS,
    "en": _EN_MARKERS,
}

_PT_ONLY_CHARS: Final = frozenset("ãõ")
_ES_ONLY_CHARS: Final = frozenset("ñ¿¡")
_CHAR_BONUS_WEIGHT: Final = 2
_MIN_SCORE: Final = 1


def _tokenize(text: str) -> list[str]:
    return [match.group(0).lower() for match in _WORD_PATTERN.finditer(text)]


def _char_bonus(text_lower: str, language: SupportedLanguage) -> int:
    if language == "pt-BR":
        return _CHAR_BONUS_WEIGHT if any(ch in _PT_ONLY_CHARS for ch in text_lower) else 0
    if language == "es":
        return _CHAR_BONUS_WEIGHT if any(ch in _ES_ONLY_CHARS for ch in text_lower) else 0
    return 0


def detect_language(text: str) -> SupportedLanguage | None:
    """Classifica `text` como `"en"`, `"pt-BR"` ou `"es"` por contagem de palavras
    diagnósticas (mais um bônus por caractere exclusivo de pt-BR/es). Devolve `None`
    quando nenhum idioma tem pontuação suficiente, ou quando dois ou mais empatam no
    topo — ambiguidade real, não uma escolha arbitrária entre eles. Pura e
    determinística: mesma entrada, mesma saída sempre, sem chamar o modelo."""
    tokens = _tokenize(text)
    if not tokens:
        return None

    lowered = text.lower()
    scores: dict[SupportedLanguage, int] = {}
    for language, markers in _MARKERS_BY_LANGUAGE.items():
        word_score = sum(1 for token in tokens if token in markers)
        scores[language] = word_score + _char_bonus(lowered, language)

    best_score = max(scores.values())
    if best_score < _MIN_SCORE:
        return None

    top_languages = [language for language, score in scores.items() if score == best_score]
    if len(top_languages) > 1:
        return None
    return top_languages[0]
