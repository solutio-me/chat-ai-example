"""Memória de conversa por sessão (`ConversationStore`), com janela limitada.

Implementação em memória (dict de processo): não é persistida nem compartilhada entre
processos — suficiente para a demo (um processo único) e para os testes do G1. Se um
dia precisar sobreviver a um restart, isso é um adaptador novo de `infrastructure`
contra o mesmo port, não uma mudança aqui.
"""

from __future__ import annotations

from collections.abc import Sequence

from barber_demo.application.llm import LlmMessage

DEFAULT_WINDOW = 20


class InMemoryConversationStore:
    """`ConversationStore` em memória, com no máximo `window` mensagens por sessão.

    Ao estourar `window`, descarta as mensagens mais antigas da sessão — não trunca o
    histórico de uma mensagem individual, nem mistura mensagens de sessões diferentes.
    """

    def __init__(self, window: int = DEFAULT_WINDOW) -> None:
        if window < 1:
            raise ValueError(f"window deve ser >= 1: {window}")
        self._window = window
        self._sessions: dict[str, list[LlmMessage]] = {}

    def append(self, session_id: str, message: LlmMessage) -> None:
        history = self._sessions.setdefault(session_id, [])
        history.append(message)
        overflow = len(history) - self._window
        if overflow > 0:
            del history[:overflow]

    def history(self, session_id: str) -> Sequence[LlmMessage]:
        return tuple(self._sessions.get(session_id, ()))
