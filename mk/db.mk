# Banco por worktree (dono: ticket D3 #32). Lógica em scripts/db.sh.
#
# O Postgres do compose é um só, compartilhado; o que é por checkout é o BANCO dentro
# dele (checkout principal = banco padrão do .env; worktree = <padrão>_<diretório>).
# Aqui o make só calcula o nome e EXPORTA as URLs já com o banco certo, para `uv run`,
# o uvicorn e o pytest (variável de ambiente vence o --env-file). Nunca imprimimos as
# URLs. DB_PER_WORKTREE=0 desliga a derivação; DB_NAME=x força o nome.

ENV_FILE ?= .env

DB_NAME_EFFECTIVE := $(shell ENV_FILE=$(ENV_FILE) DB_NAME='$(DB_NAME)' DB_PER_WORKTREE='$(DB_PER_WORKTREE)' bash scripts/db.sh name 2>/dev/null)
_DB_URL      := $(shell ENV_FILE=$(ENV_FILE) DB_NAME='$(DB_NAME)' DB_PER_WORKTREE='$(DB_PER_WORKTREE)' bash scripts/db.sh url DATABASE_URL 2>/dev/null)
_EVAL_DB_URL := $(shell ENV_FILE=$(ENV_FILE) DB_NAME='$(DB_NAME)' DB_PER_WORKTREE='$(DB_PER_WORKTREE)' bash scripts/db.sh url EVAL_DATABASE_URL _eval 2>/dev/null)
_TEST_DB_URL := $(shell ENV_FILE=$(ENV_FILE) DB_NAME='$(DB_NAME)' DB_PER_WORKTREE='$(DB_PER_WORKTREE)' bash scripts/db.sh url TEST_DATABASE_URL _test 2>/dev/null)

ifneq ($(_DB_URL),)
DATABASE_URL := $(_DB_URL)
export DATABASE_URL
endif
ifneq ($(_EVAL_DB_URL),)
EVAL_DATABASE_URL := $(_EVAL_DB_URL)
export EVAL_DATABASE_URL
endif
ifneq ($(_TEST_DB_URL),)
TEST_DATABASE_URL := $(_TEST_DB_URL)
export TEST_DATABASE_URL
endif

export DB_NAME_EFFECTIVE

DB_SH = ENV_FILE=$(ENV_FILE) COMPOSE_FILE=$(COMPOSE_FILE) DB_NAME='$(DB_NAME)' DB_PER_WORKTREE='$(DB_PER_WORKTREE)' FORCE='$(FORCE)' bash scripts/db.sh

.PHONY: db-info db-ensure db-test

db-info: ## Mostra o banco em uso por este checkout (padrão da gravação ou do worktree)
	@$(DB_SH) info

db-ensure: check-env ## Cria (idempotente) o banco deste checkout e os de eval/teste, com extensões
	@$(DB_SH) ensure

db-test: ## Testa o scripts/db.sh sem Docker (nome inválido nunca chega ao DROP)
	@bash scripts/test_db.sh

# `::` como em mk/backend.mk: contribui para `make test` sem sobrescrever os outros.
test:: db-test
