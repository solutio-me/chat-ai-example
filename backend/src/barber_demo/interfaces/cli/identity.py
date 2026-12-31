"""Identidade do cliente por sessão, atualizada por um passo EXPLÍCITO e
determinístico sobre o texto cru da mensagem do cliente — NUNCA por inferência do
modelo dentro de uma tool call.

Decisão do PM registrada no ticket G4 (#6): `ToolContext.customer_name` é preenchido
pelo orquestrador a partir do que o cliente informou na sessão, num passo explícito.
Mesma regra de identidade aplicada em B1/B2/G1/G3 (ver a seção "Ownership/identidade"
da memória do projeto): a identidade confiável nunca vem de um argumento que o modelo
escolhe, e aqui ela também não vem de uma inferência livre do modelo sobre o texto —
vem de uma regra fixa, auditável, que qualquer um pode ler sem precisar confiar no
LLM. É isso que torna `customer_name` estável entre as 3 execuções seguidas exigidas
pelo critério de aceite do ticket, mesmo que o texto livre do agente varie.

`remember()` deve ser chamado pelo chamador de `AgentService.respond` (a composição
do G4, `interfaces/cli/flow.py`) com a mensagem exata que o cliente escreveu, ANTES de
qualquer chamada de ferramenta daquele turno — nunca depois, e nunca com texto gerado
pelo modelo.
"""

from __future__ import annotations

import re

_NAME_PATTERN = re.compile(
    r"(?i)\b(?:"
    r"my name(?:'s| is)"
    r"|meu nome é|me chamo"
    r"|mi nombre es|me llamo"
    r")\s+([^.,!?;\n]+)"
)
"""Casa "my name is X"/"my name's X" (único jeito como o fluxo da seção 3 apresenta o
nome do cliente, spec §3, msg 3: "3 pm, please. My name is Alex Demo."), mais as
mesmas frases fixas em pt-BR ("meu nome é X", "me chamo X") e es ("mi nombre es X",
"me llamo X") — ticket #44: sem isso, `customer_name` nunca seria aprendido numa
conversa em português ou espanhol, e `book_appointment`/`cancel_appointment`/
`handoff_to_human` recusariam por `customer_name_required` mesmo quando o cliente já
tinha se identificado. O nome vai até a próxima pontuação ou fim da linha, nunca a
frase inteira."""


def extract_customer_name(user_message: str) -> str | None:
    """Extrai um nome de cliente de `user_message` pela regra fixa acima, ou `None`
    se nenhuma das frases (em en/pt-BR/es) aparecer. Pura e determinística: mesma
    entrada, mesma saída sempre, sem chamar o modelo."""
    match = _NAME_PATTERN.search(user_message)
    if match is None:
        return None
    name = match.group(1).strip()
    return name or None


class SessionIdentityStore:
    """Guarda, por `session_id`, o último nome de cliente que `remember()` extraiu.

    Em memória, de processo único — suficiente para a demo (um processo), como
    `InMemoryConversationStore` do G1. Uma sessão sem nome ainda conhecido devolve
    `""` (o mesmo default de `ToolContext.customer_name`); `book_appointment`,
    `cancel_appointment` e `handoff_to_human` já tratam isso como "nome do cliente
    ainda não sabido nesta conversa", sem exceção.
    """

    def __init__(self) -> None:
        self._names: dict[str, str] = {}

    def remember(self, session_id: str, user_message: str) -> None:
        """Atualiza o nome da sessão se `user_message` casar a regra fixa. Não
        sobrescreve com `None`: uma mensagem sem o padrão nunca apaga um nome já
        conhecido de uma mensagem anterior na mesma sessão."""
        name = extract_customer_name(user_message)
        if name is not None:
            self._names[session_id] = name

    def customer_name(self, session_id: str) -> str:
        return self._names.get(session_id, "")
