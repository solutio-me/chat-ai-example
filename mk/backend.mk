# Área: backend/ (Python 3.12/3.13, gerenciado com uv). Dono: ticket B0 (#14).

.PHONY: backend-install backend-lint backend-typecheck backend-test lint typecheck test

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
	cd backend && uv run mypy src tests

backend-test: ## Testes do backend (pytest)
	cd backend && uv run pytest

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
