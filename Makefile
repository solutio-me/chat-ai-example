.DEFAULT_GOAL := help

# Cada área é dona do seu include (mk/backend.mk, mk/infra.mk, mk/frontend.mk,
# mk/demo.mk). Este arquivo só inclui, lista e protege contra includes ausentes.
-include mk/*.mk

# Alvos que a gravação espera e o include (ticket) que deveria defini-los. Se o include
# ainda não existe (ticket não mergeado nesta branch), o alvo vira o aviso "não
# disponível" em vez de "No rule to make target", e `make help` continua funcionando.
# Formato: alvo|arquivo-dono|ticket
EXPECTED_TARGETS := \
	up|mk/infra.mk|D1 \
	migrate|mk/backend.mk|B3 seed|mk/backend.mk|B3 reset-demo|mk/backend.mk|B3 \
	ingest|mk/backend.mk|R3 models|mk/backend.mk|R2 flow|mk/backend.mk|G4 \
	web-build|mk/frontend.mk|F0 evals|mk/backend.mk|E1 \
	setup|mk/demo.mk|D2 demo|mk/demo.mk|D2 demo-scripted|mk/backend.mk|H2 doctor|mk/demo.mk|D2

_tgt  = $(word 1,$(subst |, ,$(1)))
_file = $(word 2,$(subst |, ,$(1)))
_tkt  = $(word 3,$(subst |, ,$(1)))
_missing = $(foreach e,$(EXPECTED_TARGETS),$(if $(wildcard $(call _file,$(e))),,$(e)))

define _unavailable_stub
.PHONY: $(1)
$(1):
	@echo "$(1): não disponível — falta $(2) (ticket $(3)). Rode 'make help'."; exit 1
endef

$(foreach e,$(_missing),$(eval $(call _unavailable_stub,$(call _tgt,$(e)),$(call _file,$(e)),$(call _tkt,$(e)))))

.PHONY: help
help: ## Lista os alvos disponíveis
	@echo "Alvos disponíveis:"
	@grep -hE '^[a-zA-Z0-9_.-]+:+.*## ' $(MAKEFILE_LIST) | sort -t: -k1,1 -u | \
		awk '{ name = $$0; sub(/:.*/, "", name); printf "  %-18s %s\n", name, substr($$0, index($$0, "## ") + 3) }'
	@echo ""
	@echo "Gravação: make setup && make up migrate seed ingest web-build doctor demo"
	@echo "Includes presentes: $(wildcard mk/*.mk)"
	@$(foreach e,$(_missing),echo "  NÃO DISPONÍVEL: $(call _tgt,$(e)) (falta $(call _file,$(e)), ticket $(call _tkt,$(e)))";)
