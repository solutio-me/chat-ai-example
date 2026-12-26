# Área: backend/evals/ (harness + os 10 casos da seção 5 da spec). Dono: ticket E0 (#9).

.PHONY: evals

evals: ## Roda os evals: Camada 1 (contrato, reaproveita B1/B2, e G3 quando mergeado) + Camada 2 (harness, autoteste com agente falso)
	# Camada 1 — contrato/invariantes sem modelo (`docs/arquitetura-demo.md` §8):
	# os testes unitários já existentes de B1 e B2 (reaproveitados, não duplicados).
	# G3 (#5, registro de ferramentas) ainda não está mergeado nesta branch (em
	# revisão); quando mergear, seus testes em tests/unit entram aqui sozinhos, sem
	# precisar editar este alvo.
	cd backend && uv run pytest tests/unit -q
	# Camada 2 — harness dos 10 casos + seu autoteste com agente falso (prova o
	# FORMATO ✓/✗, a ausência de contagem e os exit codes). Rodar os 10 casos contra
	# o agente REAL fica para o ticket E1 (ainda não composto nesta branch).
	cd backend && uv run pytest tests/evals -q
