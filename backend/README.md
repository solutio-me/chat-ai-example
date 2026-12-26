# Backend: Barber House Demo

Agente, API e casos de uso (Python). Dados 100% fictícios — "demo with fictional data".

## Python e gerenciador de pacotes

- **Python 3.12 ou 3.13** (fixado em `pyproject.toml` via `requires-python`). O `python3`
  do sistema é 3.15.2, mas bibliotecas de ML (ex.: embeddings) podem não ter wheels
  prontos para versões tão novas ainda — por isso a fixação.
- **uv** é o gerenciador: instala o Python certo sozinho (`uv python install 3.13`, se
  necessário) e resolve/instala as dependências em `.venv`. Não há `requirements.txt`.

```bash
make backend-install   # uv sync --all-groups (instala tudo, inclusive dev)
make lint               # ruff + import-linter (contrato de camadas)
make typecheck          # mypy --strict
make test               # pytest
```

Ou diretamente, de dentro de `backend/`:

```bash
uv sync --all-groups
uv run pytest
```

## Camadas (Clean Architecture)

```
src/barber_demo/
  domain/          # entidades, value objects, regras puras — não importa nada acima
  application/     # casos de uso, ports (typing.Protocol), eventos do agente
  infrastructure/  # Postgres, embeddings, Anthropic, config, logging
  interfaces/      # HTTP, MCP, CLI
```

A dependência só aponta para dentro (`interfaces → infrastructure → application →
domain`). Dois contratos do [import-linter](https://import-linter.readthedocs.io/)
(`[tool.importlinter]` em `pyproject.toml`) impõem isso: um `layers` para a inversão
entre as camadas do próprio projeto, e um `forbidden` que proíbe `domain`/`application`
de importar qualquer biblioteca de framework (`fastapi`, `psycopg`, `anthropic` etc.)
direto — sem ele, nada impediria domain de depender de um driver de banco mesmo
respeitando a ordem das camadas. `tests/architecture/test_layers.py` prova os dois:
roda o `lint-imports` de verdade (subprocess) limpo, e de novo depois de escrever um
arquivo temporário em `domain/` que importa `infrastructure`.

## Dependências por grupo

Todas as dependências previstas pelo projeto já estão declaradas em
`[dependency-groups]` (PEP 735), uma por área (`fastapi`, `anthropic`, `psycopg`,
`pgvector`, `embeddings`, `mcp`, `test`, `lint`, `typecheck`, `arch`), para que os
tickets da Onda 1 não precisem editar este arquivo em paralelo (conflito de merge). O
grupo `dev` inclui todos os outros; `make backend-install` instala com `--all-groups`.

Embeddings: **fastembed** (ONNX), não sentence-transformers (PyTorch) — mais leve e
determinístico para rodar só local (decisão registrada na memória do projeto).

## Configuração

`barber_demo.infrastructure.config.Settings.from_env()` lê (sem nenhuma delas no
código-fonte, só em `.env`, fora do versionamento):

| Variável | Uso |
|---|---|
| `NOW` | Relógio fixo opcional (ISO 8601), para evals e gravação estável |
| `BUSINESS_TZ` | Fuso da barbearia fictícia (ex.: "tomorrow afternoon") |
| `DATABASE_URL` | Conexão com o Postgres (RAG + agenda) |
| `ANTHROPIC_API_KEY` | Chave da API da Anthropic |
| `ANTHROPIC_MODEL` | Modelo usado pelo agente |
| `AGENT_MODE` | `scripted` (fluxo roteirizado) ou `real` |
| `USE_MCP` | Liga o wrapper MCP fino (opcional) sobre as ferramentas |

`Settings.from_env()` valida na fronteira e levanta `SettingsError` listando toda
variável inválida de uma vez (`AGENT_MODE` fora de `scripted`/`real`, `BUSINESS_TZ`
que não é um fuso IANA, `NOW` que não é ISO 8601 com fuso, `USE_MCP` que não é um
booleano reconhecido) — nunca o valor de `ANTHROPIC_API_KEY`/`DATABASE_URL`, mesmo
quando a variável inválida é outra. `Settings.redacted()` e `Settings.__repr__` nunca
expõem essas duas; `barber_demo.infrastructure.logging.configure_logging()` faz o
mesmo (recursivamente, por substring de nome de campo) para qualquer campo logado via
`extra={"fields": {...}}`, que fica sob a chave `"fields"` do JSON — nunca misturado
com `level`/`logger`/`message`.

## Fora de escopo aqui (B0)

Casos de uso, adaptadores, API e agente — isso é dos tickets da Onda 1 em diante
(B1, B2, B3, R1-R3, G1-G4, H1-H2, E0). Este ticket só declara a fundação: camadas,
entidades, ports e tooling.
