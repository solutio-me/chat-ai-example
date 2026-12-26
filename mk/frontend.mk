# Frontend Flutter Web (dono: ticket F0). Incluído pelo Makefile raiz.

FRONTEND_DIR ?= frontend
FLUTTER      ?= flutter
WEB_DEVICE   ?= chrome
WEB_PORT     ?= 8085
WEB_SERVE_PORT ?= 8086
# Porta da API roteirizada (make web-api-fake), para BACKEND=http sem o backend.
FAKE_API_PORT ?= 8787
# Modo do backend: scripted (fake em memória) ou http (API real, a partir do F1).
BACKEND      ?= scripted
API_BASE_URL ?=

WEB_DEFINES := --dart-define=BACKEND=$(BACKEND) --dart-define=API_BASE_URL=$(API_BASE_URL)

.PHONY: web-deps web-run web-build web-serve web-test web-analyze web-api-fake

web-deps: ## Frontend: baixa as dependências do Flutter
	cd $(FRONTEND_DIR) && $(FLUTTER) pub get

web-run: web-deps ## Frontend: roda o app (WEB_DEVICE=chrome|web-server, BACKEND=scripted|http)
	cd $(FRONTEND_DIR) && $(FLUTTER) run -d $(WEB_DEVICE) --web-port $(WEB_PORT) \
		--web-hostname localhost $(WEB_DEFINES)

# --no-web-resources-cdn empacota o CanvasKit em build/web: nada vem de CDN em runtime.
web-build: web-deps ## Frontend: build de release offline em frontend/build/web
	cd $(FRONTEND_DIR) && $(FLUTTER) build web --release --no-web-resources-cdn \
		--no-source-maps --no-wasm-dry-run $(WEB_DEFINES)

web-serve: ## Frontend: serve frontend/build/web em http://localhost:$(WEB_SERVE_PORT)
	cd $(FRONTEND_DIR)/build/web && python3 -m http.server $(WEB_SERVE_PORT) --bind 127.0.0.1

web-test: web-deps ## Frontend: testes de unidade e de widget
	cd $(FRONTEND_DIR) && $(FLUTTER) test

web-analyze: web-deps ## Frontend: análise estática estrita e formatação
	cd $(FRONTEND_DIR) && dart format --output=none --set-exit-if-changed lib test tool
	cd $(FRONTEND_DIR) && $(FLUTTER) analyze --fatal-infos

# Responde o contrato com os fixtures de contracts/fixtures (CORS liberado).
# Use com: make web-run BACKEND=http API_BASE_URL=http://127.0.0.1:8787
web-api-fake: web-deps ## Frontend: API roteirizada local (fixtures) em http://127.0.0.1:$(FAKE_API_PORT)
	cd $(FRONTEND_DIR) && dart run tool/scripted_api_server.dart --port=$(FAKE_API_PORT)
