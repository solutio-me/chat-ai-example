# Área: backend/ (Python 3.12/3.13, gerenciado com uv). Dono: ticket B0 (#14).

# Mesmo .env do mk/infra.mk (D1): `uv run` NÃO carrega .env sozinho, por isso os
# alvos de banco abaixo passam --env-file explicitamente.
ENV_FILE ?= .env

.PHONY: backend-install backend-lint backend-typecheck backend-test backend-test-slow \
	backend-models backend-migrate backend-seed backend-reset-demo demo-scripted \
	backend-ingest backend-ask-kb backend-flow backend-evals \
	lint typecheck test models migrate seed reset-demo ingest ask-kb flow evals

backend-install: ## Instala todas as dependências do backend (uv sync --all-groups)
	@command -v uv >/dev/null 2>&1 || { \
		echo "uv não encontrado. Instale: https://docs.astral.sh/uv/getting-started/installation/"; \
		exit 1; \
	}
	cd backend && uv sync --all-groups

backend-lint: ## Lint do backend: ruff + contrato de camadas (import-linter)
	cd backend && uv run ruff check .
	cd backend && uv run lint-imports pyproject.toml

backend-typecheck: ## Checagem de tipos do backend (mypy --strict)
	# `evals` (ticket E0, `backend/evals/`) é checado junto: mesmo rigor (--strict) do
	# resto do backend, embora viva fora de `src/barber_demo` (não é Clean Architecture).
	cd backend && uv run mypy src evals tests

backend-test: ## Testes do backend (pytest, sem os lentos — ver backend-test-slow)
	cd backend && uv run pytest

# Dono: ticket H2 (#7). AGENT_MODE=scripted explícito na linha de comando (nunca do
# .env local do operador): sobe `/chat` com o `ScriptedAgent`, sem LLM, sem chave, sem
# Postgres — "destrava o frontend sem esperar o agente real" (critério de aceite do
# ticket). Nenhum segredo chega perto deste alvo de propósito.
# --timeout-graceful-shutdown (H2b, #35): o uvicorn espera as conexões existentes
# fecharem ANTES de rodar o evento `lifespan.shutdown()` da aplicação (onde o
# `asyncio.Event` de app.py é sinalizado) — com `/events` ou `/chat` ainda abertos,
# esse sinal nunca chega a tempo e o processo travaria para sempre em "Waiting for
# connections to close" sem este teto. Confirmado contra o uvicorn real (QA do #35).
demo-scripted: ## Sobe a API em AGENT_MODE=scripted (sem LLM, sem chave, sem Postgres)
	cd backend && AGENT_MODE=scripted uv run uvicorn barber_demo.interfaces.http.main:app \
		--port 8000 --timeout-graceful-shutdown 2

# Alvos de banco (B3, dono: infrastructure/postgres/ e backend/migrations/).
# Todos dependem de check-env (mk/infra.mk, D1): falham cedo e com mensagem clara se
# faltar .env ou o Docker não estiver rodando, em vez de um erro de conexão confuso.

backend-migrate: check-env db-ensure ## Aplica as migrations pendentes no Postgres (idempotente)
	cd backend && uv run --env-file ../$(ENV_FILE) python -m barber_demo.infrastructure.postgres.migrations

backend-seed: check-env ## Semeia dados fictícios idempotentes (serviços + 1 horário ocupado "amanhã")
	cd backend && uv run --env-file ../$(ENV_FILE) python -m barber_demo.infrastructure.postgres.seed

# `reset-db` (mk/infra.mk) apaga o volume e recria o contêiner vazio; como
# pré-requisito (não `$(MAKE)` aninhado) a ordem reset-db → migrate → seed é
# garantida sem o overhead de um sub-make por etapa.
backend-reset-demo: reset-db backend-migrate backend-seed ## Reseta o banco, migra e semeia do zero

migrate: backend-migrate ## Aplica as migrations pendentes no Postgres
seed: backend-seed ## Semeia dados fictícios idempotentes no Postgres
reset-demo: backend-reset-demo ## Reseta o banco (apaga os dados), migra e semeia do zero

# Dono: ticket R2 (#19). Baixa o modelo de embeddings uma vez para um cache local
# ignorado pelo git (backend/.cache/fastembed); a partir daí o adaptador roda offline.
backend-models: ## Baixa (uma vez) o modelo de embeddings para backend/.cache/fastembed
	cd backend && uv run python -m barber_demo.infrastructure.embeddings.download

backend-test-slow: ## Testes do backend incluindo o teste lento/real de embeddings (requer `make models` antes)
	cd backend && uv run pytest --runslow

# Dono: ticket R3 (#4). Requer `make models` (cache de embeddings) e o banco de pé
# (check-env, mk/infra.mk, D1) — falha cedo e com mensagem clara se faltar um dos dois.
backend-ingest: check-env ## Ingestão idempotente de backend/kb/*.md em kb_chunks (upsert por hash, remove órfãos)
	cd backend && uv run --env-file ../$(ENV_FILE) python -m barber_demo.infrastructure.postgres.knowledge_ingest

backend-ask-kb: check-env ## Consulta o retrieval sem LLM: make ask-kb Q="pergunta" (trechos, scores, decisão)
	cd backend && uv run --env-file ../$(ENV_FILE) python -m barber_demo.infrastructure.postgres.knowledge_ask "$(Q)"

ingest: backend-ingest ## Ingestão idempotente da base de conhecimento no Postgres
ask-kb: backend-ask-kb ## Consulta o retrieval sem LLM: make ask-kb Q="pergunta"

# Dono: ticket G4 (#6). Requer AGENT_MODE=real, ANTHROPIC_API_KEY/ANTHROPIC_MODEL e o
# banco migrado/semeado/ingerido (reset-demo + ingest) — falha cedo, com mensagem
# clara (sem stack trace), se faltar algum deles. Rodar `make reset-demo` entre
# execuções, como pede o critério de aceite de "3 execuções seguidas".
backend-flow: check-env ## Roda o fluxo de 5 mensagens da seção 3 contra o agente real (requer chave Anthropic com saldo)
	cd backend && uv run --env-file ../$(ENV_FILE) python -m barber_demo.interfaces.cli.flow

flow: backend-flow ## Roda o fluxo da seção 3 contra o agente real e imprime a trajetória + estado final

# Dono: ticket E1 (#27). Liga `python -m evals live` (evals/live.py) ao agente real:
# mesmos requisitos do `flow` acima, MAIS a base de conhecimento ingerida (make
# ingest). `evals/live.py` reseta o banco a cada caso (TRUNCATE): nunca contra
# DATABASE_URL (que é, por convenção, o Postgres compartilhado do projeto) — é por
# isso que EVAL_DATABASE_URL é uma variável SEPARADA, obrigatória e sem valor
# padrão (revisão do Revisor Python): defina-a no seu .env (ou exporte antes de
# `make evals`) com a URL de um banco isolado e descartável, nunca igual a
# DATABASE_URL. Sem ela, `evals live` falha cedo com mensagem clara, não trunca
# nada.
backend-evals: check-env ## Roda os 10 casos de eval contra o agente real (requer EVAL_DATABASE_URL: banco isolado, nunca o compartilhado)
	cd backend && uv run --env-file ../$(ENV_FILE) python -m evals live

evals: backend-evals ## Roda os evals contra o agente real (passou/não passou, sem contagem)

# `lint`/`typecheck`/`test` usam regra de dois-pontos duplos (`::`) de propósito: é o
# único jeito do make deixar vários mk/*.mk (backend, frontend, infra) contribuírem
# cada um a sua própria receita para o MESMO alvo sem que o último `include`
# sobrescreva os anteriores em silêncio (com `:` simples, só a última receita vale).
# AVISO para quem criar mk/infra.mk (D1) ou mk/frontend.mk (F0): usem `::` aqui também.
# Misturar `::` com `:` no mesmo alvo é erro de make ("target file ... has both :: and
# : entries"), então um engano é barulhento, não silencioso — mas ainda assim avisem.
lint:: backend-lint ## Lint de todas as áreas do projeto
typecheck:: backend-typecheck ## Checagem de tipos de todas as áreas do projeto
test:: backend-test ## Testes de todas as áreas do projeto
models:: backend-models ## Prepara os modelos locais de todas as áreas (download único; depois roda offline)
