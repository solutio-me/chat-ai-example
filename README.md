# Chat IA Example: Barber House Demo

Demo de agente de atendimento por chat (dados fictícios): responde por RAG, agenda de verdade num sistema de teste, transfere para humano com resumo e roda evals antes de cada versão.

> Demo with fictional data. Não é o agente de nenhum cliente.

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `backend/` | Agente, API e casos de uso (Python) |
| `frontend/` | Simulador de chat e painel da equipe (Flutter Web) |
| `infra/` | Docker Compose, Postgres + pgvector |
| `mk/` | Includes do Makefile, um por área |
| `contracts/` | Contrato da API |
| `docs/` | Especificação e planos |

## Começando

```
make help
```

## Convenções

- Branch: `feat/<codigo>-<slug>` (ex.: `feat/b1-agendamento`).
- PR sempre com `--base main`, usando o template em `.github/pull_request_template.md`.
- Nenhum segredo no repositório: use `.env` (ignorado) a partir de `.env.example`.
