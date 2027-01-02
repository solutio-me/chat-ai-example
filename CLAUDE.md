# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Estado atual

Há código: backend Python (Clean Architecture), frontend Flutter Web, Postgres + pgvector em Docker e evals. A especificação em `docs/Demo-agente-whatsapp-spec-2026-12.md` continua sendo a fonte da verdade do que construir; `docs/arquitetura-demo.md` e `docs/api-contract.md` (congelado) detalham o desenho.

O agente real e sua composição (G4) existem e rodam pelo CLI `make flow`. O `/chat` em SSE (H2) existe. Ainda **não** existe (ticket à parte) a integração Flutter + API (F5). `interfaces/http/main.py` (o que o `make demo` sobe) ainda compõe a API do painel com repositórios em memória.

**Banco por worktree (D3):** o Postgres do compose é um só, mas cada worktree usa o seu próprio banco (`<padrão>_<diretório>`); o checkout principal usa o padrão `barber_house`, o da gravação. `make reset-demo` / `reset-db` mostram qual banco será apagado, pedem para digitar o nome (`FORCE=1` em uso não interativo) e **nunca removem o volume** nem tocam em outro banco. O make exporta `DATABASE_URL`, `EVAL_DATABASE_URL` (`_eval`) e `TEST_DATABASE_URL` (`_test`) já com o banco do checkout; `make db-info` e `make doctor` mostram qual é. Nunca rode reset, evals ou testes de integração contra o banco padrão da gravação num worktree (`DB_PER_WORKTREE=0` desliga a proteção).

## Comandos

Tudo pelo `make` na raiz (`make help` lista os alvos; os que dependem de algo ausente aparecem como "não disponível"). Cada área tem seu include em `mk/*.mk`.

| Para | Comando |
|---|---|
| Preparar a máquina (`.env`, deps backend e Flutter, modelo de embeddings) | `make setup` |
| Subir o banco, migrar, semear, ingerir a KB | `make up migrate seed ingest` |
| Zerar o banco **deste checkout** (pede confirmação; `FORCE=1`) | `make reset-demo` (depois `make ingest`); `make db-info` mostra qual |
| Build do frontend (offline, `BACKEND=http`; `DEMO_BACKEND=scripted` para o fake) | `make web-build` |
| Rodar a demo (API + build web, mesma origem, `DEMO_PORT`, padrão 8000) | `make demo` (API + web) / `make demo-scripted` (só API roteirizada, sem modelo nem Postgres) |
| Check de pré-voo da gravação (`OK`/`FAIL`, nunca imprime segredo) | `make doctor` |
| Lint, tipos, testes do backend | `make lint`, `make typecheck`, `make test` (`make backend-test-slow` inclui o teste real de embeddings; a integração de `tests/integration/` é pulada com aviso sem `TEST_DATABASE_URL` no `.env` — ver "Um banco por worktree" no README) |
| Lint e testes do frontend | `make web-analyze`, `make web-test` |
| Fluxo da seção 3 contra o agente real, sem UI (`AGENT_MODE=real`, chave com saldo) | `make flow` |
| Evals (passou / não passou) | `make evals` (roda contra o agente real e exige `EVAL_DATABASE_URL`, um banco separado, nunca igual a `DATABASE_URL`) |
| Consultar o retrieval sem LLM | `make ask-kb Q="pergunta"` |
| Frontend em desenvolvimento | `make web-run` (`BACKEND=scripted\|http`), `make web-api-fake` |

Variáveis do `.env` que o `make doctor` confere: `AGENT_MODE` (`real` para gravar), `ANTHROPIC_API_KEY` e `ANTHROPIC_MODEL` (nunca impressas), `NOW` (ISO 8601 **com fuso**, o backend recusa sem; deve ser igual ao do contrato, `2026-06-18T13:00:00-07:00`, fonte única em `contracts/fixtures/README.md`, senão FAIL), `EVAL_DATABASE_URL` (separada de `DATABASE_URL`). `TEST_DATABASE_URL` (separada das duas, só para `tests/integration/`, nome do banco terminado em `_test`, nunca `barber_house`) não é conferida pelo doctor — sem ela a integração só é pulada, nunca falha a gravação.

`LOG_LEVEL` (opcional): `make evals` mostra por padrão só o relatório passou/não passou; `LOG_LEVEL=DEBUG make evals` traz de volta o log JSON de cada turno do agente, para depurar.

Gravação: `make setup && make up migrate seed ingest web-build doctor demo`. O backend usa uv (Python 3.12/3.13); os alvos de banco passam `--env-file ../.env` ao `uv run`.

## O que é

Demo de 1 a 2 minutos de um agente de atendimento por chat, para um vídeo de proposta. Cenário fictício "Barber House Demo". O agente: responde por RAG, agenda de verdade num sistema de teste, transfere para humano (reembolso, reclamação) com resumo, e tem 10 evals rodados antes de cada versão.

## Arquitetura (spec seção 4; decisões D1 a D8 em `docs/arquitetura-demo.md`)

- Python 3.12 em Clean Architecture (`domain` / `application` / `infrastructure` / `interfaces`, contrato imposto pelo import-linter), FastAPI. A camada `LlmClient` do agente tem dois adaptadores atrás do MESMO port (D3; tickets #60 a #65): `LangChainLlmClient` (`langchain-anthropic`, `infrastructure/langchain/`) e `AnthropicLlmClient` (SDK direto da Anthropic, `infrastructure/anthropic/`). `LLM_BACKEND=langchain|anthropic` escolhe qual roda, só em `interfaces/composition.py` (ticket L4/#63); o padrão continua `anthropic` — não mude isso sem confirmação explícita do usuário. **Sem LangGraph** (fora do escopo). Claude pela API da Anthropic (`ANTHROPIC_API_KEY` em `.env`, nunca no código). Tracing remoto do LangChain/LangSmith (`LANGCHAIN_TRACING_V2`/`LANGSMITH_TRACING_V2`/`LANGCHAIN_TRACING`/`LANGSMITH_TRACING`/`LANGCHAIN_HANDLER`/`LANGSMITH_API_KEY`/`LANGCHAIN_API_KEY`) nunca pode estar ativo — `build_composition` já recusa a montagem cedo se detectar qualquer um, e `make doctor` já confere (código mergeado no #63, não depende de confirmação).
- **Decisão L6 (#65, registrada 02/01):** o `AnthropicLlmClient` NÃO é aposentado — fica como **fallback/rollback documentado**, sem data para remoção. Rollback: `LLM_BACKEND=anthropic` no `.env` (já o padrão hoje) sempre volta ao SDK direto sem mudar código — só a variável de ambiente e um restart/redeploy do processo (do container, em deploy no Coolify); dependências e testes dos DOIS adaptadores continuam no repo. O padrão só vira `langchain` depois de uma release estável (gate de evals do ticket CI3, #52, PR #54) e com confirmação explícita do usuário — este ticket não mudou o padrão.
- **Determinismo:** sem `temperature` e sem `effort` na chamada ao modelo (o modelo configurado rejeita `effort`). A estabilidade vem do prompt, do relógio fixo (`NOW`), do seed idempotente e de evals que afirmam comportamento, não texto exato.
- Ferramentas (módulo único, com wrapper MCP fino **opcional**, tickets M1/M2): `get_free_slots`, `book_appointment` (nunca dois no mesmo horário), `cancel_appointment` (regra das 2 horas), `handoff_to_human(reason, summary)`.
- RAG em pgvector (PostgreSQL em Docker local); agenda no mesmo Postgres ou SQLite.
- Canal é um **simulador de chat** (Flutter Web, servido pela API na mesma origem), não WhatsApp. Painel da equipe mostra o resumo da transferência.
- Evals em pytest (`make evals`, `backend/evals/`): conversas roteirizadas, relógio fixo, temperatura baixa, saída só "passou / não passou" **sem contar casos**. Os 10 casos estão na seção 5 da spec.
- Local é o padrão de desenvolvimento e gravação. Opcionalmente, o exemplo pode ser implantado num Coolify auto-hospedado (sem SaaS de IA), como ambiente de demonstração — não é requisito da demo nem do vídeo. Sem AgentCore, LangSmith, Langfuse, CrewAI nem fine-tuning.

## Regras que não podem ser quebradas

- Só dados inventados. Nada de código, prompt, dado ou nome de cliente real: construir do zero. A lista de nomes vetados fica num arquivo local ignorado pelo git (`.local/real-client-names.txt`, um nome por linha), lido por `test_kb_content.py`.
- O fluxo de 5 a 6 mensagens da seção 3 deve dar o mesmo resultado em 3 execuções seguidas antes de gravar.
- O caso de eval 8 é teste de guardrail do demo, não "proteção contra prompt injection".
- Não citar a versão do modelo Claude no vídeo nem nas propostas.
- Nenhuma chave, token ou ID de conta visível na tela da gravação.

## Convenções

- Respostas ao usuário em português; textos do agente e do vídeo em inglês ("demo with fictional data").
- Sem linhas de atribuição ao Claude Code em commits ou descrições de MR/PR.
- `.agentsroom/` e `.mcp.json` são infraestrutura do AgentsRoom, não edite.
