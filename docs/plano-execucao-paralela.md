# Plano de execução paralela: demo "Barber House" (frontend Flutter)

> Preparado pelo PM em 26/12/2026. Substitui a ordem de construção da seção 12 de `docs/arquitetura-demo.md` (frontend htmx vira **Flutter Web**).
> Backlog: épico **#1**, 27 tickets filhos. Códigos entre colchetes (`[B1]`) são os mesmos dos títulos dos tickets.

## 1. Fluxo de entrega (vale para todo ticket)

| Etapa | Quem | O que acontece |
|---|---|---|
| 1. Analisar e planejar | Quem implementa | Antes de codar, comentário interno no ticket com o plano: arquivos, riscos, testes |
| 2. Implementar | Backend Python, Frontend Flutter, DevOps | Worktree própria, branch `feat/<codigo>-<slug>` |
| 3. Code review | Revisor Python (Python e infra). **Flutter: Revisor Flutter** | Clean Architecture, boas práticas, regra de dependência |
| 4. QA | Engenheiro QA, só onde o ticket marca "QA: sim" | Frontend: navegador integrado, operando a tela de verdade |
| 5. PR para `main` | Quem implementou | `gh pr create --base main`, sem linhas de atribuição ao Claude Code |

Exceção: **[D0]** faz o commit inicial direto na `main` (não existe base para um PR ainda).

## 2. Como o paralelismo foi obtido

1. **Contrato primeiro.** [A0] congela a API e publica fixtures golden (`contracts/fixtures/`). Frontend e backend testam contra os mesmos arquivos.
2. **Clean Architecture com ports.** [B0] declara entidades e ports. Depois dele, agenda, handoff, RAG, loop do agente, cliente Anthropic, API e evals andam em paralelo, cada um contra uma interface (com fakes em memória).
3. **Backend fake no Flutter.** [F0] entrega um `ScriptedBackend` em memória; as telas [F2] e [F3] e o cliente [F1] não esperam o backend.
4. **Modo roteirizado na API.** [H2] inclui `AGENT_MODE=scripted`: a UI integra ([F5]) sem esperar o agente real ([G4]).
5. **Zero conflito de arquivo.** Cada ticket é dono de pastas; `pyproject.toml` e `pubspec.yaml` já nascem com todas as dependências; o `Makefile` raiz só inclui `mk/*.mk` (um por área).

## 3. Grafo de dependências

```mermaid
flowchart TD
  D0["D0 Bootstrap Git #12"] --> A0["A0 Contrato + arquitetura Flutter #13"]
  D0 --> B0["B0 Fundação backend #14"]
  D0 --> D1["D1 Compose Postgres+pgvector #2"]
  D0 --> F0["F0 Scaffold Flutter #3"]

  B0 --> B1["B1 Agendamento #15"]
  B0 --> B2["B2 Handoff #16"]
  B0 --> B3["B3 Adaptadores Postgres #17"]
  D1 --> B3
  B0 --> R1["R1 KB + chunker #18"]
  B0 --> R2["R2 Embeddings locais #19"]
  B0 --> G1["G1 Loop do agente #20"]
  B0 --> G2["G2 Adaptador Anthropic #21"]
  B0 --> H1["H1 API painel + eventos #22"]
  A0 --> H1
  B0 --> E0["E0 Harness de evals #9"]
  F0 --> F1["F1 Cliente SSE Flutter #23"]
  A0 --> F1
  F0 --> F2["F2 Tela de chat #24"]
  F0 --> F3["F3 Painel da equipe #25"]

  R1 --> R3["R3 Retrieval pgvector #4"]
  R2 --> R3
  D1 --> R3
  B1 --> G3["G3 Registro de ferramentas #5"]
  B2 --> G3
  G1 --> H2["H2 /chat SSE + modo roteirizado #7"]
  H1 --> H2
  G3 --> M1["M1 Servidor MCP (opcional) #8"]
  D1 --> D2["D2 Makefile, doctor, README #26"]
  H1 --> D2
  F0 --> D2
  R3 --> D2
  E0 --> D2

  G1 --> G4["G4 Agente real + CLI 3x #6"]
  G2 --> G4
  G3 --> G4
  R3 --> G4
  B3 --> G4
  F1 --> F5["F5 Integração Flutter + API #10"]
  F2 --> F5
  F3 --> F5
  H2 --> F5

  E0 --> E1["E1 Estabilizar evals #27"]
  G4 --> E1
  M1 --> M2["M2 Agente como cliente MCP (opcional) #28"]
  G4 --> M2

  E1 --> P1["P1 Ensaio final 3x #11"]
  F5 --> P1
  D2 --> P1
```

**Caminho crítico:** D0 → B0 → B1/B2 → G3 → G4 → E1 → P1 (7 ciclos de ticket). O trilho do Flutter (F0 → F1/F2/F3 → F5) tem folga porque usa o modo roteirizado.

## 4. Ondas e agentes (duplicar quando houver paralelismo)

| Onda | Tickets | Em paralelo | Backend Python | Frontend Flutter | DevOps | Architect |
|---|---|---|---|---|---|---|
| Início | D0 | 1 | | | 1 | |
| 0 | A0, B0, D1, F0 | 4 | 1 | 1 | 1 | 1 |
| 1 | B1, B2, B3, R1, R2, G1, G2, H1, E0, F1, F2, F3 | **12** | 9 | 3 | | |
| 2 | R3, G3, H2 | 3 | 3 | | | |
| 3 | G4, F5, D2, M1 (opc.) | 4 | 2 | 1 | 1 | |
| 4 | E1, M2 (opc.) | 2 | 2 | | | |
| 5 | P1 (QA) | 1 | | | | |

Revisores e QA acompanham cada onda: no pico, cerca de **3 Revisores Python e 3 QA** em paralelo.

**Recomendação de teto:** começar com `parallel = 6` implementadores (a onda 1 tem 12 prontos; os menores B2, R1, B1 terminam cedo e liberam vaga). Subir se a máquina e a cota aguentarem.

## 5. Mapa de tickets

| Cód | Ticket | Executor | Revisão | QA |
|---|---|---|---|---|
| D0 | #12 Bootstrap do Git | DevOps | não | não |
| A0 | #13 Arquitetura Flutter + contrato | Architect | não | não |
| B0 | #14 Fundação backend | Backend | Revisor Python | sim |
| D1 | #2 Compose Postgres + pgvector | DevOps | Revisor Python | sim |
| F0 | #3 Scaffold Flutter | Frontend | Revisor Flutter | sim |
| B1 | #15 Agendamento | Backend | Revisor Python | não |
| B2 | #16 Handoff | Backend | Revisor Python | não |
| B3 | #17 Adaptadores Postgres | Backend | Revisor Python | sim |
| R1 | #18 KB + chunker | Backend | Revisor Python | não |
| R2 | #19 Embeddings locais | Backend | Revisor Python | sim |
| G1 | #20 Loop do agente | Backend | Revisor Python | não |
| G2 | #21 Adaptador Anthropic | Backend | Revisor Python | sim |
| H1 | #22 API do painel | Backend | Revisor Python | sim |
| E0 | #9 Harness de evals | Backend | Revisor Python | sim |
| F1 | #23 Cliente SSE Flutter | Frontend | Revisor Flutter | sim |
| F2 | #24 Tela de chat | Frontend | Revisor Flutter | sim |
| F3 | #25 Painel da equipe | Frontend | Revisor Flutter | sim |
| R3 | #4 Retrieval pgvector | Backend | Revisor Python | sim |
| G3 | #5 Registro de ferramentas | Backend | Revisor Python | não |
| H2 | #7 /chat SSE + roteirizado | Backend | Revisor Python | sim |
| M1 | #8 Servidor MCP (opcional) | Backend | Revisor Python | sim |
| D2 | #26 Makefile, doctor, README | DevOps | Revisor Python | sim |
| G4 | #6 Agente real + CLI | Backend | Revisor Python | sim |
| F5 | #10 Integração Flutter + API | Frontend | Revisor Flutter | sim |
| E1 | #27 Estabilizar evals | Backend | Revisor Python | sim |
| M2 | #28 Cliente MCP (opcional) | Backend | Revisor Python | sim |
| P1 | #11 Ensaio final 3x | QA | não | é o próprio |

## 6. Riscos e pontos de atenção

1. **A `main` não tem commit.** Sem [D0] não há worktree por ticket nem PR. Exige OK do usuário (commit e push). `graphify-out/` é material do curso de MBA: decidir se entra no repositório.
2. **Latência de merge entre ondas.** Um ticket só destrava os seguintes quando seu PR é mergeado. Se o merge for manual, ele vira o gargalo do caminho crítico.
3. **Não há revisor de Flutter.** O "Revisor Python" não cobre Dart. Os 5 tickets Flutter (F0, F1, F2, F3, F5) ficam sem code review até definir quem revisa.
4. **Flutter Web e o QA no navegador.** Flutter desenha em canvas: sem `Semantics` e `ValueKey` o QA não lê nem clica. Está exigido em F0, F2 e F3.
5. **Streaming do `POST /chat` no Flutter Web.** `EventSource` só faz GET e o `BrowserClient` do `http` não entrega o corpo em stream. [F1] começa com um spike; se falhar, muda o contrato (avisar o PM).
6. **Build offline.** O CanvasKit vem de CDN por padrão. [F0] valida o empacotamento local; a gravação não pode depender de rede.
7. **Python do sistema é 3.15.2.** Bibliotecas de embeddings podem não ter wheels. [B0] fixa 3.12 ou 3.13; [R2] verifica antes de escolher entre PyTorch e ONNX.
8. **Estabilidade do agente.** Temperatura 0 não garante texto idêntico. Por isso os evals afirmam comportamento ([E0]) e há um ticket só para estabilizá-los ([E1]), antes do ensaio ([P1]).
9. **O "Revisor Python" roda em modelo pequeno (haiku).** Para os PRs críticos (B0, G1, G4, H2) vale considerar um modelo maior.
10. **Pré-requisito do usuário:** `ANTHROPIC_API_KEY` com saldo, só no `.env`, para G2 (teste vivo), G4, E1 e P1.
11. **MCP é opcional.** M1 e M2 não bloqueiam a gravação; o P1 decide se entra.
12. **Custo.** Até 12 implementadores mais revisores e QA simultâneos. O teto de paralelismo controla isso.

## 7. Decisões do usuário (26/12/2026)

- Commit inicial e push da `main` autorizados (D0 #12); ficam de fora `graphify-out/`, `.agentsroom/`, `.mcp.json`, `.claude/`, `.env`.
- **Revisor Flutter** criado (agente `Revisor Flutter`, Sonnet, só code review de Dart/Flutter).
- Merge dos PRs: o agente faz squash merge após Revisor e QA aprovarem.
- Board: lanes `In Review` (ativada), `QA` (agente qa) e `PR` (quem implementou; abre o PR e faz o merge) antes de `Done`.
- **Quem indica o revisor:** o desenvolvedor, ao terminar. Python, SQL, Docker e infra vão para o Revisor Python; Dart/Flutter para o Revisor Flutter; ticket sem código segue o campo "Revisão" do cabeçalho. Ele registra a escolha em comentário interno, envia o pedido ao revisor (`agents_send`, com branch, arquivos e como testar) e só move para QA após a aprovação. A regra está no prompt da lane In Review.
