"""Contexto de execução de uma ferramenta: o que o orquestrador (G1/G4) sabe sobre a
sessão, nunca o que o modelo propôs como argumento de uma chamada de ferramenta.

`session_id`, `customer_name` e `recent_context` nunca aparecem no JSON Schema de
`handoff_to_human`, e `customer_name` nunca aparece no de `book_appointment` nem no de
`cancel_appointment` (ver `application/tools/schemas.py`): são sempre injetados aqui
pelo chamador, a partir da sessão, e usados por `ToolRegistry` no lugar de qualquer
campo de texto livre que o modelo proponha. É a mesma regra de identidade que a revisão
de G1 registrou e que B1 (agendamento) e B2 (handoff) já aplicam nos próprios casos de
uso: a identidade confiável é sempre a sessão, nunca um argumento do modelo.

Quem aprende o nome do cliente durante a conversa e o fixa aqui, uma vez por sessão,
é o orquestrador (G1/G4) — nunca uma ferramenta individual lendo um argumento do
modelo. A correção da revisão do G3 (Revisor Python) foi exatamente fechar a brecha de
`book_appointment` receber `customer_name` do modelo: antes disso, um prompt injetado
podia "batizar" uma reserva com o nome de outra pessoa e, como `cancel_appointment`
compara posse por nome, usar essa mesma sessão para cancelar um agendamento alheio já
existente sob aquele nome.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ToolContext:
    """Dados de sessão injetados pelo chamador de `ToolRegistry.call`, fora do controle
    do modelo.

    `recent_context` default para `""` porque só `handoff_to_human` o usa.
    `customer_name` default para `""` porque `get_free_slots` não precisa de identidade
    alguma (leitura pura, sem dono); `book_appointment`, `cancel_appointment` e
    `handoff_to_human` todos exigem `customer_name` não-vazio — sem ele, o caso de uso
    por trás devolve um erro tipado pedindo para a ferramenta perguntar o nome do
    cliente antes de agir (nunca uma exceção).
    """

    session_id: str
    customer_name: str = ""
    recent_context: str = ""
