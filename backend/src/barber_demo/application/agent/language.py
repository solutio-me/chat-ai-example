"""Idioma de resposta por sessão (ticket #44), atualizado por um passo EXPLÍCITO e
determinístico sobre o texto cru da mensagem do cliente — nunca por inferência do
modelo. Mesmo padrão já usado para `customer_name`
(`interfaces/cli/identity.py`, `SessionIdentityStore`): uma regra fixa e auditável,
não uma chamada ao LLM, decide o estado da sessão.

`remember()` é chamado por `AgentService._run_turn` a cada turno, com a mensagem
exata que o cliente escreveu, antes de montar o system prompt. Uma detecção
ambígua (`detect_language` devolve `None`) nunca apaga o idioma já conhecido da
sessão — evita que uma resposta curta do cliente ("sim", "3pm", um nome) troque o
idioma no meio de uma conversa só porque não tinha palavra diagnóstica nenhuma.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from barber_demo.domain.i18n import SupportedLanguage, detect_language

DEFAULT_LANGUAGE: SupportedLanguage = "en"
"""Idioma da demo gravada (inglês) e dos 10 evals — nenhuma sessão nova, ou mensagem
sem nenhuma palavra diagnóstica ainda, muda esse padrão (decisão 3 do ticket #44:
os evals em inglês continuam passando sem alteração)."""


@dataclass(slots=True)
class SessionLanguageStore:
    """Guarda, por `session_id`, o último idioma que `remember()` detectou com
    confiança. Em memória, de processo único — mesmo padrão de
    `InMemoryConversationStore` e `SessionIdentityStore`, suficiente para a demo."""

    _languages: dict[str, SupportedLanguage] = field(default_factory=dict)

    def remember(self, session_id: str, user_message: str) -> None:
        """Atualiza o idioma da sessão se `user_message` for classificada com
        confiança. Não sobrescreve com `None`: uma mensagem ambígua nunca apaga um
        idioma já conhecido de uma mensagem anterior na mesma sessão."""
        detected = detect_language(user_message)
        if detected is not None:
            self._languages[session_id] = detected

    def language(self, session_id: str) -> SupportedLanguage:
        return self._languages.get(session_id, DEFAULT_LANGUAGE)
