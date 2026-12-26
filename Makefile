.DEFAULT_GOAL := help

# Cada área é dona do seu include (mk/backend.mk, mk/infra.mk, mk/frontend.mk).
-include mk/*.mk

.PHONY: help
help: ## Lista os alvos disponíveis
	@echo "Alvos disponíveis:"
	@grep -hE '^[a-zA-Z0-9_.-]+:.*## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "} {printf "  %-18s %s\n", $$1, $$2}'
	@echo ""
	@echo "Includes presentes: $(wildcard mk/*.mk)"
