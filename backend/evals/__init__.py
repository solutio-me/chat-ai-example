"""Harness de evals (ticket E0): mecanismo + os 10 casos da seção 5 da spec.

Pacote independente de `barber_demo` (não faz parte da Clean Architecture nem do
contrato de camadas do import-linter) porque é ferramenta de avaliação, não produto:
depende livremente de qualquer camada através de `AgentFacade` (`evals.dsl`), uma
interface própria dos evals — mais rica que o `AgentEvent` do SSE porque precisa
conferir os ARGUMENTOS completos de cada chamada de ferramenta, não só nome+status.

Duas camadas (seção 8 de `docs/arquitetura-demo.md`):
- Camada 1 (contrato, sem modelo): os testes unitários já existentes de B1 e B2 em
  `backend/tests/unit` — não duplicados aqui, só reaproveitados por `make evals`.
  G3 (#5, registro de ferramentas) ainda não está mergeado nesta branch (em revisão);
  quando mergeado, seus testes entram sozinhos em `make evals` (caminho genérico,
  sem precisar editar nada aqui) — não presuma que já rodam antes disso.
- Camada 2 (comportamento): os 10 casos deste pacote, rodados contra um `AgentFacade`.

Antes de o agente real existir (G1-G4, ainda não mergeados nesta branch), o pacote é
provado com agentes FALSOS — ver `evals.fakes` e `python -m evals {pass,fail}`. Rodar
contra o agente real de verdade é o ticket E1, fora do escopo daqui.
"""
