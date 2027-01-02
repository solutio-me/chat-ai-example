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
make test               # pytest (sem o teste lento de embeddings — ver abaixo)
make models             # baixa o modelo de embeddings uma vez (backend/.cache/fastembed)
make backend-test-slow  # pytest --runslow (inclui o teste real de embeddings; rode `make models` antes)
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

## Embeddings locais (R2)

`infrastructure/embeddings/` implementa o port `EmbeddingModel` (`application/ports.py`)
sobre `fastembed` (ONNX), 100% local e sem chave:

- `fastembed_adapter.FastEmbedAdapter` — adaptador real. `EMBEDDING_MODEL_NAME`
  (`intfloat/multilingual-e5-large`, multilíngue desde o ticket #44 — ver a KB em
  inglês respondida em pt-BR/es) e `EMBEDDING_DIMENSION` (`1024`, a dimensão da
  coluna `vector(1024)` que a migration `004` recria) são constantes em
  `constants.py`, não variáveis de ambiente — trocar o modelo sem atualizar a
  dimensão junto quebraria o adaptador, que valida a forma do vetor contra essa
  constante a cada chamada. Modelos da família E5 exigem prefixar o texto com
  `"query: "` (pergunta) ou `"passage: "` (documento) antes de embedar — por isso
  `embed()` e `embed_many()` deixaram de ser a mesma chamada por baixo (ver
  docstring do módulo).
- Offline por padrão (`allow_download=False`): assume que o cache
  (`backend/.cache/fastembed/`, ignorado pelo git) já foi preenchido por `make models`
  e nunca acessa a rede sozinho — nem o app nem os testes dependem de internet.
  `threads=1` é proposital: elimina a não-determinismo de ponto flutuante que a redução
  paralela do ONNX Runtime pode introduzir entre execuções.
- `stub.StubEmbeddingModel` — fake determinístico (hash + normalização, sem
  `fastembed`/ONNX/rede) para o resto da suíte: mesma dimensão e vetores normalizados
  do adaptador real, sem pagar o custo do modelo de verdade.
- `download.py` — ponto de entrada de `make models`: único lugar do projeto autorizado
  a baixar o modelo; mede e imprime tempo de carga e de uma consulta (relevante para a
  gravação ao vivo).

Testes em `tests/unit/infrastructure/embeddings/`: os do stub rodam sempre; os do
adaptador real são `@pytest.mark.slow` (pulados por padrão, `tests/conftest.py`) e usam
o mesmo cache que `make models` preenche, não um diretório temporário — provam
exatamente o fluxo de QA do ticket ("`make models` do zero e depois offline"):
conformidade com o port, vetor normalizado na dimensão certa, lote preserva a ordem de
entrada, mesmo texto gera o mesmo vetor em 3 processos separados (não só 3 chamadas no
mesmo processo) e funciona com `HF_HUB_OFFLINE=1` contra o cache quente. Um teste à
parte (não `slow`) prova que, com cache vazio e offline forçado, o adaptador falha
rápido e com mensagem clara (sem tentar rede).

```bash
make models             # 1x: baixa o modelo para backend/.cache/fastembed
make backend-test-slow  # depois, 100% offline: roda o teste real de embeddings
```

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
| `LLM_BACKEND` | `anthropic` (padrão, `AnthropicLlmClient` sobre o SDK direto) ou `langchain` (`LangChainLlmClient` sobre `ChatAnthropic`), ambos atrás do mesmo port `application.ports.LlmClient` (`_build_llm_client` em `interfaces/composition.py`, ticket L4/#63). `AnthropicLlmClient` é mantido como fallback/rollback documentado, não um código de transição a remover (decisão L6, #65): rollback é `LLM_BACKEND=anthropic` no `.env` + restart/redeploy do processo, sem mudar código |
| `AGENT_MODE` | `scripted` (fluxo roteirizado) ou `real` |
| `USE_MCP` | Liga o wrapper MCP fino (opcional) sobre as ferramentas |
| `CORS_ALLOW_ORIGINS` | Origens liberadas para CORS (lista separada por vírgula), só para desenvolvimento do Flutter Web em outra porta (`flutter run`). Vazia por padrão — em gravação/produção o frontend é servido pela mesma origem (H1), sem CORS. |

`Settings.from_env()` valida na fronteira e levanta `SettingsError` listando toda
variável inválida de uma vez (`AGENT_MODE` fora de `scripted`/`real`, `BUSINESS_TZ`
que não é um fuso IANA, `NOW` que não é ISO 8601 com fuso, `USE_MCP` que não é um
booleano reconhecido) — nunca o valor de `ANTHROPIC_API_KEY`/`DATABASE_URL`, mesmo
quando a variável inválida é outra. `Settings.redacted()` e `Settings.__repr__` nunca
expõem essas duas; `barber_demo.infrastructure.logging.configure_logging()` faz o
mesmo (recursivamente, por substring de nome de campo) para qualquer campo logado via
`extra={"fields": {...}}`, que fica sob a chave `"fields"` do JSON — nunca misturado
com `level`/`logger`/`message`.

## API do painel da equipe (H1)

`barber_demo.interfaces.http.app.create_app()` monta `GET /health`, `/appointments`,
`/handoffs` e `/events` (SSE), mais os estáticos do Flutter Web (`frontend/build/web`,
com fallback de SPA — sem o build, a API sobe do mesmo jeito e só avisa no log).

- **Sem autenticação.** `GET /appointments` e `GET /handoffs` não exigem login e
  devolvem dados pessoais (`customer_name`, `summary`), ainda que fictícios. Decisão
  registrada (revisão do #22, confirmada pelo PM): aceitável só para esta demo local,
  com dados 100% inventados. **Nunca publicar em host público sem autenticação.**
- **`GET /health.db` testa a conexão de verdade**, não só se `DATABASE_URL` está
  configurada (`barber_demo.interfaces.http.main._ping_database`, uma conexão curta,
  não o pool) — `docs/api-contract.md` §9 só permite `"ok"`/`"down"`, por isso não há
  um terceiro valor tipo "configured" para quando a URL existe mas o Postgres não
  responde.

## `/chat` e `session_id` (H2, H3)

`barber_demo.interfaces.http.chat.build_chat_router()` monta `POST /chat` (SSE),
ligado ao `ScriptedAgent` (`AGENT_MODE=scripted`) ou ao agente real (`AGENT_MODE=real`;
`main.py` compõe via `interfaces.composition.build_composition`, G4, e embrulha o
`AgentService` com o passo de identidade do CLI antes de cada turno, ticket H3). Em
`AGENT_MODE=real`, configuração ausente ou inválida (`DATABASE_URL`,
`ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, banco fora do ar) aparece na SUBIDA do
processo (mensagem clara no stderr, `exit 1`, nunca stack trace de `psycopg`/
`anthropic`) — não existe um modo degradado que só falha no primeiro `/chat`.
`session_id` é escolhido pelo próprio cliente e só precisa bater com
`^[A-Za-z0-9_-]{1,64}$` (`docs/api-contract.md` §1.2) — aceita até 1 caractere.

- **`session_id` é identificador de conversa, não credencial.** Não há login nem
  verificação de posse: qualquer cliente que souber ou adivinhar o `session_id` de
  outra pessoa continua a conversa dela. Decisão registrada (revisão do #7, confirmada
  pelo PM): aceitável só para esta demo local, com dados 100% inventados, um operador.
  **Nunca publicar em host público sem autenticação.** O regex e os fixtures golden
  (`contracts/fixtures/chat/*.request.json`, todos com `"session_id": "demo-session"`)
  ficam congelados como estão — endurecer a validação aqui quebraria o contrato (A0) e
  o Flutter já mesclado (F1, que gera `tab-xxxxxxxxxxxx`).
- **Guarda que vale para o agente real (G4, #6; reforçada pelo H3 no caminho HTTP):**
  o agente não pode tratar `session_id` como autorização. `cancel_appointment` só pode
  agir sobre agendamentos da própria sessão (identidade resolvida pelo servidor, nunca
  por um argumento que o modelo ou o cliente escolham); `tests/integration/postgres/
  test_http_real_agent_composition.py` prova isso contra o Postgres de verdade também
  quando o agente real é composto pelo processo HTTP, não só pelo CLI (`make flow`).

## Fora de escopo aqui (B0)

Casos de uso, adaptadores, API e agente — isso é dos tickets da Onda 1 em diante
(B1, B2, B3, R1-R3, G1-G4, H1-H2, E0). Este ticket só declara a fundação: camadas,
entidades, ports e tooling.
