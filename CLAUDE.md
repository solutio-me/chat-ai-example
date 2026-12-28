# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Estado atual

Há código: backend Python (Clean Architecture), frontend Flutter Web, Postgres + pgvector em Docker e evals. A especificação em `docs/Demo-agente-whatsapp-spec-2026-12.md` continua sendo a fonte da verdade do que construir; `docs/arquitetura-demo.md` e `docs/api-contract.md` (congelado) detalham o desenho. `graphify-out/` é o grafo do material do MBA, não do código.

O agente real e sua composição (G4) existem e rodam pelo CLI `make flow`. Ainda **não** existem (tickets à parte): `/chat` com SSE (H2), e a integração Flutter + API (F5). `interfaces/http/main.py` (o que o `make demo` sobe) ainda compõe a API do painel com repositórios em memória.

**Cuidado:** `make reset-demo` / `reset-db` apagam o volume do Postgres, que é **compartilhado por todos os checkouts e worktrees** (mesmo nome de projeto do compose). Não rode com outro agente ou ensaio em andamento (o ticket D3 #32 vai endurecer isso).

## Comandos

Tudo pelo `make` na raiz (`make help` lista os alvos; os que dependem de algo ausente aparecem como "não disponível"). Cada área tem seu include em `mk/*.mk`.

| Para | Comando |
|---|---|
| Preparar a máquina (`.env`, deps backend e Flutter, modelo de embeddings) | `make setup` |
| Subir o banco, migrar, semear, ingerir a KB | `make up migrate seed ingest` |
| Zerar o banco (apaga dados) | `make reset-demo` (depois `make ingest`) |
| Build do frontend (offline, `BACKEND=http`; `DEMO_BACKEND=scripted` para o fake) | `make web-build` |
| Rodar a demo (API + build web, mesma origem, `DEMO_PORT`, padrão 8000) | `make demo` / `make demo-scripted` |
| Check de pré-voo da gravação (`OK`/`FAIL`, nunca imprime segredo) | `make doctor` |
| Lint, tipos, testes do backend | `make lint`, `make typecheck`, `make test` (`make backend-test-slow` inclui o teste real de embeddings) |
| Lint e testes do frontend | `make web-analyze`, `make web-test` |
| Fluxo da seção 3 contra o agente real, sem UI (`AGENT_MODE=real`, chave com saldo) | `make flow` |
| Evals (passou / não passou) | `make evals` (roda contra o agente real e exige `EVAL_DATABASE_URL`, um banco separado, nunca igual a `DATABASE_URL`) |
| Consultar o retrieval sem LLM | `make ask-kb Q="pergunta"` |
| Frontend em desenvolvimento | `make web-run` (`BACKEND=scripted\|http`), `make web-api-fake` |

Variáveis do `.env` que o `make doctor` confere: `AGENT_MODE` (`real` para gravar), `ANTHROPIC_API_KEY` e `ANTHROPIC_MODEL` (nunca impressas), `NOW` (ISO 8601 **com fuso**, o backend recusa sem), `EVAL_DATABASE_URL` (separada de `DATABASE_URL`).

Gravação: `make setup && make up migrate seed ingest web-build doctor demo`. O backend usa uv (Python 3.12/3.13); os alvos de banco passam `--env-file ../.env` ao `uv run`.

## O que é

Demo de 1 a 2 minutos de um agente de atendimento por chat, para um vídeo de proposta no Upwork. Cenário fictício "Barber House Demo". O agente: responde por RAG, agenda de verdade num sistema de teste, transfere para humano (reembolso, reclamação) com resumo, e tem 10 evals rodados antes de cada versão.

## Arquitetura (spec seção 4; decisões D1 a D8 em `docs/arquitetura-demo.md`)

- Python 3.12 em Clean Architecture (`domain` / `application` / `infrastructure` / `interfaces`, contrato imposto pelo import-linter), FastAPI. O agente é um **loop próprio de tool-use no SDK da Anthropic** (D3; diverge da spec, que pedia LangChain), sem LangGraph; Claude pela API da Anthropic (`ANTHROPIC_API_KEY` em `.env`, nunca no código).
- **Determinismo:** sem `temperature` e sem `effort` na chamada ao modelo (o modelo configurado rejeita `effort`). A estabilidade vem do prompt, do relógio fixo (`NOW`), do seed idempotente e de evals que afirmam comportamento, não texto exato.
- Ferramentas (módulo único, com wrapper MCP fino **opcional**, tickets M1/M2): `get_free_slots`, `book_appointment` (nunca dois no mesmo horário), `cancel_appointment` (regra das 2 horas), `handoff_to_human(reason, summary)`.
- RAG em pgvector (PostgreSQL em Docker local); agenda no mesmo Postgres ou SQLite.
- Canal é um **simulador de chat** (Flutter Web, servido pela API na mesma origem), não WhatsApp. Painel da equipe mostra o resumo da transferência.
- Evals em pytest (`make evals`, `backend/evals/`): conversas roteirizadas, relógio fixo, temperatura baixa, saída só "passou / não passou" **sem contar casos**. Os 10 casos estão na seção 5 da spec.
- Só local: sem nuvem, sem AgentCore, sem LangSmith, Langfuse, CrewAI nem fine-tuning.

## Regras que não podem ser quebradas

- Só dados inventados. Nada de código, prompt, dado ou nome de cliente real (Yeda Health, Smart Fit Nutri etc.): construir do zero.
- O fluxo de 5 a 6 mensagens da seção 3 deve dar o mesmo resultado em 3 execuções seguidas antes de gravar.
- O caso de eval 8 é teste de guardrail do demo, não "proteção contra prompt injection".
- Não citar a versão do modelo Claude no vídeo nem nas propostas.
- Nenhuma chave, token ou ID de conta visível na tela da gravação.

## Convenções

- Respostas ao usuário em português; textos do agente e do vídeo em inglês ("demo with fictional data").
- Sem linhas de atribuição ao Claude Code em commits ou descrições de MR/PR.
- Para perguntas sobre o conteúdo do MBA, consulte antes o grafo: `graphify query "<pergunta>"` (usa `graphify-out/graph.json`). Cobertura parcial: receitas, anti-padrões e checklists de dois playbooks ficaram de fora.
- `.agentsroom/` e `.mcp.json` são infraestrutura do AgentsRoom, não edite.
