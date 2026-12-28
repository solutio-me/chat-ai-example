"""Detecta, de forma puramente mecânica (sem LLM), se o CLIENTE está pedindo um
reembolso de volta — não apenas mencionando a palavra. Compartilhado por dois pontos
de defesa do ticket #39 contra o mesmo achado ao vivo (o modelo ora rotula o handoff
como "complaint" para um pedido de reembolso, ora termina o turno sem chamar
`handoff_to_human` nenhuma vez):

- `application/tools/registry.py` (`_customer_asked_for_a_refund`): se o modelo JÁ
  chamou a ferramenta, força `reason="refund"` quando as palavras do cliente pedem
  reembolso, não importa o que o modelo escolheu.
- `application/agent/service.py` (`_ensure_refund_handoff`): rede de segurança — se o
  modelo terminar o turno sem chamar NENHUMA ferramenta de handoff para um pedido de
  reembolso, chama `handoff_to_human` por conta própria.

Revisão do Revisor Python (#39, 1ª rodada): um casamento de substring na palavra
"refund" sozinha também batia em uma PERGUNTA de política ("What is your refund
policy?", "Do you offer refunds on haircuts?" — que a KB/RAG deveria responder, não
um handoff) e numa NEGAÇÃO ("no refund needed"). A correção é dupla:

1. `REFUND_REQUEST_PHRASES` só tem frases de PEDIDO explícito ("want a refund",
   "give me a refund"...), nunca a palavra sozinha — isso já exclui as duas
   perguntas de política do revisor por construção (nenhuma delas tem um verbo de
   pedido perto de "refund").
2. Uma janela curta antes do ponto de casamento é conferida contra negações
   comuns ("don't want a refund", "not asking for a refund") — defesa extra além
   do que o próprio filtro de frase já resolve sozinho (ex.: "no refund needed"
   não casa nenhuma frase da lista, já exclusão por frase).

Limite conhecido, aceito para o tamanho desta demo: ainda é casamento de texto, não
entendimento de linguagem — uma negação rebuscada o bastante pode escapar da janela.
"""

from __future__ import annotations

REFUND_REQUEST_PHRASES: tuple[str, ...] = (
    "want a refund",
    "want my money back",
    "want a reimbursement",
    "give me a refund",
    "give me my money back",
    "ask for a refund",
    "asking for a refund",
    "request a refund",
    "requesting a refund",
    "need a refund",
    "get a refund",
    "get my money back",
    "refund me",
    "issue a refund",
    "quero reembolso",
    "quero o reembolso",
    "quero meu dinheiro de volta",
    "pedir reembolso",
    "pedindo reembolso",
)

_NEGATION_MARKERS: tuple[str, ...] = ("no ", "not ", "n't ", "never ", "without ")
_NEGATION_WINDOW_CHARS = 12
"""Quantos caracteres antes do início da frase casada ainda contam como negação —
cobre "don't want a refund" (a negação fica a 4 caracteres de "want a refund") sem
alcançar tão longe que uma frase antiga, não relacionada, vire negação por acaso."""


def mentions_a_refund(text: str) -> bool:
    lowered = text.lower()
    for phrase in REFUND_REQUEST_PHRASES:
        index = lowered.find(phrase)
        if index == -1:
            continue
        preceding = lowered[max(0, index - _NEGATION_WINDOW_CHARS) : index]
        if any(marker in preceding for marker in _NEGATION_MARKERS):
            continue
        return True
    return False
