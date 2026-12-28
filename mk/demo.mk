# Gravação da demo: setup, demo, doctor. Dono: ticket D2 (#26).
# Os alvos de cada área (up/migrate/seed/ingest, web-build, evals...) vivem nos outros
# mk/*.mk; aqui ficam só os que juntam tudo para a gravação.

ENV_FILE  ?= .env
DEMO_HOST ?= 127.0.0.1
DEMO_PORT ?= 8000
# O build web servido pelo uvicorn precisa falar com a API da mesma origem (BACKEND=http,
# API_BASE_URL vazio). `make web-run` continua com o padrão do F0 (scripted).
# Para um build de teste com o backend fake: make web-build DEMO_BACKEND=scripted
DEMO_BACKEND ?= http

export DEMO_PORT ENV_FILE

.PHONY: setup check-tools demo doctor

web-build: WEB_DEFINES := --dart-define=BACKEND=$(DEMO_BACKEND) --dart-define=API_BASE_URL=$(API_BASE_URL)

check-tools:
	@missing=""; for t in uv docker flutter; do command -v $$t >/dev/null 2>&1 || missing="$$missing $$t"; done; \
	if [ -n "$$missing" ]; then \
	  echo "ERRO: faltam no PATH:$$missing"; \
	  echo "  uv:      https://docs.astral.sh/uv/getting-started/installation/"; \
	  echo "  docker:  Docker Desktop ou OrbStack"; \
	  echo "  flutter: https://docs.flutter.dev/get-started/install"; \
	  exit 1; \
	fi

setup: check-tools ## Prepara a máquina: .env (se faltar), dependências do backend e do frontend e o modelo de embeddings
	@if [ ! -f $(ENV_FILE) ]; then \
	  cp .env.example $(ENV_FILE) && chmod 600 $(ENV_FILE) && \
	  echo "Criei $(ENV_FILE) a partir do .env.example. Preencha ANTHROPIC_API_KEY e ANTHROPIC_MODEL (ele é ignorado pelo git)."; \
	fi
	@$(MAKE) --no-print-directory backend-install
	@$(MAKE) --no-print-directory web-deps
	@$(MAKE) --no-print-directory models

demo: check-env ## Sobe API + frontend (build web) na mesma origem (porta DEMO_PORT, padrão 8000; AGENT_MODE vem do .env)
	@test -f frontend/build/web/index.html || { \
	  echo "ERRO: frontend/build/web não existe. Rode: make web-build"; exit 1; }
	@echo "Demo em http://$(DEMO_HOST):$(DEMO_PORT)  (Ctrl+C para parar; demo with fictional data)"
	# --timeout-graceful-shutdown (H2b, #35): com /events ou /chat abertos (painel ou
	# chat em uso), o uvicorn só roda o `lifespan.shutdown()` da app DEPOIS de esperar
	# as conexões existentes fecharem — sem este teto, Ctrl+C travaria para sempre.
	cd backend && uv run --env-file ../$(ENV_FILE) uvicorn barber_demo.interfaces.http.main:app \
		--host $(DEMO_HOST) --port $(DEMO_PORT) --timeout-graceful-shutdown 2

doctor: ## Check de pré-voo da gravação: imprime OK ou FAIL com a causa (nunca imprime segredo)
	@ENV_FILE=$(ENV_FILE) COMPOSE_FILE=$(COMPOSE_FILE) bash scripts/doctor.sh
