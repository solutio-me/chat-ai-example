"""Loop do agente (tool-use): `AgentService`, prompts e memória de conversa.

Sem rede, sem banco e sem chave — tudo atrás dos ports de `application.ports`,
testado com um `LlmClient` roteirizado (ver `tests/unit/agent`).
"""

from __future__ import annotations
