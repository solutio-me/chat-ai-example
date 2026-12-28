"""Detecta, de forma puramente mecânica (sem LLM), se um texto do CLIENTE pede um
reembolso de volta. Compartilhado por dois pontos de defesa do ticket #39 contra o
mesmo achado ao vivo (o modelo ora rotula o handoff como "complaint" para um pedido
de reembolso, ora termina o turno sem chamar `handoff_to_human` nenhuma vez):

- `application/tools/registry.py` (`_customer_asked_for_a_refund`): se o modelo JÁ
  chamou a ferramenta, força `reason="refund"` quando as palavras do cliente pedem
  reembolso, não importa o que o modelo escolheu.
- `application/agent/service.py` (`_ensure_refund_handoff`): rede de segurança — se o
  modelo terminar o turno sem chamar NENHUMA ferramenta de handoff para um pedido de
  reembolso, chama `handoff_to_human` por conta própria.

Limite conhecido, aceito para o tamanho desta demo: casamento de substring simples,
sem negação ("no refund needed" ainda bateria) e sem suporte a outros idiomas além
do inglês/português destas 3 frases.
"""

from __future__ import annotations

REFUND_PHRASES: tuple[str, ...] = ("refund", "money back", "reembolso")


def mentions_a_refund(text: str) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in REFUND_PHRASES)
