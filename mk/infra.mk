# Infra local: Postgres + pgvector (dono: infra/, mk/infra.mk, .env.example)

COMPOSE_FILE ?= infra/docker-compose.yml
ENV_FILE     ?= .env
COMPOSE      := docker compose --env-file $(ENV_FILE) -f $(COMPOSE_FILE)
DB_WAIT_SECS ?= 60

.PHONY: check-env check-port up down reset-db psql db-wait

check-env:
	@test -f $(ENV_FILE) || { echo "ERRO: $(ENV_FILE) não existe. Rode: cp .env.example .env (e preencha)."; exit 1; }
	@command -v docker >/dev/null || { echo "ERRO: docker não encontrado no PATH."; exit 1; }
	@docker info >/dev/null 2>&1 || { echo "ERRO: o daemon do Docker não está rodando. Abra o Docker Desktop."; exit 1; }

# Lê só POSTGRES_PORT/DATABASE_URL do .env (nunca executa o arquivo como shell).
# Só falha se a porta estiver ocupada por OUTRO processo (o nosso contêiner rodando é ok).
check-port: check-env
	@port=$$(sed -n 's/^POSTGRES_PORT=//p' $(ENV_FILE) | tail -1 | tr -d '\r"'"'"' '); port=$${port:-5432}; \
	case "$$port" in ''|*[!0-9]*|??????*) echo "ERRO: POSTGRES_PORT inválida em $(ENV_FILE): $$port (use só dígitos, até 5)."; exit 1;; esac; \
	if [ "$$port" -lt 1024 ] || [ "$$port" -gt 65535 ]; then echo "ERRO: POSTGRES_PORT fora do intervalo 1024-65535: $$port."; exit 1; fi; \
	url=$$(sed -n 's/^DATABASE_URL=//p' $(ENV_FILE) | tail -1 | tr -d '\r"'"'"' '); \
	urlport=$$(printf '%s' "$$url" | sed -n 's|^[a-z+]*://[^@]*@[^:/]*:\([0-9]*\).*|\1|p'); \
	if [ -n "$$urlport" ] && [ "$$urlport" != "$$port" ]; then \
	  echo "AVISO: a porta de DATABASE_URL ($$urlport) difere de POSTGRES_PORT ($$port) no $(ENV_FILE)."; fi; \
	if [ -z "$$($(COMPOSE) ps -q db 2>/dev/null)" ] && nc -z 127.0.0.1 "$$port" 2>/dev/null; then \
	  echo "ERRO: a porta $$port já está em uso por outro processo."; \
	  echo "      Libere-a ou mude POSTGRES_PORT (e DATABASE_URL) no $(ENV_FILE)."; exit 1; \
	fi

up: check-port ## Sobe o Postgres + pgvector e espera ficar saudável
	@$(COMPOSE) up -d db
	@$(MAKE) --no-print-directory db-wait
	@$(MAKE) --no-print-directory db-ensure

db-wait: check-env ## Espera o banco ficar saudável (falha após DB_WAIT_SECS)
	@cid=$$($(COMPOSE) ps -q db); \
	[ -n "$$cid" ] || { echo "ERRO: o contêiner do banco não está rodando. Rode: make up"; exit 1; }; \
	printf "Aguardando o Postgres"; i=0; \
	while [ $$i -lt $(DB_WAIT_SECS) ]; do \
	  st=$$(docker inspect -f '{{.State.Health.Status}}' $$cid 2>/dev/null); \
	  if [ "$$st" = "healthy" ]; then echo " ok"; exit 0; fi; \
	  if [ "$$st" = "unhealthy" ] || [ "$$(docker inspect -f '{{.State.Status}}' $$cid 2>/dev/null)" = "exited" ]; then \
	    echo ""; echo "ERRO: o Postgres falhou ($$st). Veja: docker compose -f $(COMPOSE_FILE) logs db"; exit 1; fi; \
	  printf "."; i=$$((i+1)); sleep 1; \
	done; \
	echo ""; echo "ERRO: o Postgres não ficou saudável em $(DB_WAIT_SECS)s. Veja: docker compose -f $(COMPOSE_FILE) logs db"; exit 1

down: check-env ## Derruba o Postgres (mantém os dados)
	@$(COMPOSE) down --remove-orphans

# D3 (#32): NÃO apaga o volume. Apaga só o banco DESTE checkout (ver `make db-info`),
# depois de mostrar qual é e pedir para digitar o nome (FORCE=1 para uso não interativo).
reset-db: up ## APAGA o banco deste checkout (pede confirmação; FORCE=1 pula) e recria vazio
	@DB_NAME='$(DB_NAME)' DB_PER_WORKTREE='$(DB_PER_WORKTREE)' ENV_FILE=$(ENV_FILE) COMPOSE_FILE=$(COMPOSE_FILE) FORCE='$(FORCE)' bash scripts/db.sh reset

psql: check-env ## Abre o psql no banco do demo
	@$(COMPOSE) exec db sh -c 'exec psql -U "$$POSTGRES_USER" -d "$(DB_NAME_EFFECTIVE)"'
