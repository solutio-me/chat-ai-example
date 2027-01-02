# Chat IA Example: Barber House Demo

Demo de agente de atendimento por chat (dados fictícios): responde por RAG, agenda de verdade num sistema de teste, transfere para humano com resumo e roda evals antes de cada versão.

> **Demo with fictional data.** Não é o agente de nenhum cliente e não é WhatsApp.

## O que a demo é (e o que não é)

- É um **simulador de chat** (Flutter Web) com um painel da equipe ao lado, para um vídeo de 1 a 2 minutos. O cenário é uma barbearia inventada, a "Barber House".
- **Não é** o agente de nenhum cliente: nenhum código, prompt, dado ou nome de cliente real entra aqui.
- **Não é** WhatsApp: o canal é só o simulador. Não há integração com WhatsApp, nuvem, AgentCore, LangSmith nem Langfuse. Tudo roda na sua máquina.
- Os evals mostram **passou / não passou**, sem contar casos.

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `backend/` | Agente, API e casos de uso (Python) |
| `frontend/` | Simulador de chat e painel da equipe (Flutter Web) |
| `infra/` | Docker Compose, Postgres + pgvector |
| `mk/` | Includes do Makefile, um por área |
| `scripts/` | Scripts de apoio (`doctor.sh`, o check de pré-voo) |
| `contracts/` | Contrato da API |
| `docs/` | Material de trabalho local, fora do git (`.gitignore`) |

## Pré-requisitos

- [uv](https://docs.astral.sh/uv/getting-started/installation/) (instala o Python 3.12/3.13 sozinho)
- Docker (Docker Desktop ou OrbStack), em execução
- [Flutter](https://docs.flutter.dev/get-started/install) com suporte a web
- Rede na primeira vez, só para baixar as dependências e o modelo de embeddings (depois tudo roda offline)
- Para o agente real: uma `ANTHROPIC_API_KEY` com saldo

## Como subir

```bash
git clone <este repositório> && cd chat-ia-example
make setup
```

`make setup` cria o `.env` a partir do `.env.example` (se não existir), instala as dependências do backend e do frontend e baixa o modelo de embeddings. **Abra o `.env` e preencha `ANTHROPIC_API_KEY` e `ANTHROPIC_MODEL`.** O `.env` é ignorado pelo git; nunca versione uma chave.

Depois:

```bash
make up migrate seed ingest web-build doctor demo
```

| Alvo | O que faz |
|---|---|
| `make up` | Sobe o Postgres + pgvector (Docker) e espera ficar saudável |
| `make migrate` / `make seed` | Cria as tabelas e semeia dados fictícios (idempotente) |
| `make ingest` | Ingere a base de conhecimento fictícia (`backend/kb/`) no pgvector (idempotente) |
| `make web-build` | Build de release do Flutter Web em `frontend/build/web` (sem CDN em runtime) |
| `make doctor` | Check de pré-voo: `OK` ou `FAIL` com a causa e o comando de correção |
| `make demo` | Sobe a API e o frontend na **mesma origem**: <http://127.0.0.1:8000> |
| `make demo-scripted` | Sobe só a API em `AGENT_MODE=scripted` (sem modelo, sem chave, sem Postgres), porta 8000 |
| `make flow` | Roda o fluxo de 5 mensagens da seção 3 contra o agente real, sem UI (exige `AGENT_MODE=real`, chave com saldo e o banco semeado + ingerido) |
| `make evals` | Roda os 10 casos contra o agente real e mostra passou / não passou, sem contagem. Exige chave com saldo e `EVAL_DATABASE_URL` (banco isolado) |
| `make reset-demo` | **Apaga o banco deste checkout** (mostra qual e pede para digitar o nome; `FORCE=1` para uso não interativo), recria, migra e semeia. Não remove o volume nem toca nos bancos de outros checkouts. Rode `make ingest` depois |
| `make db-info` | Mostra o banco em uso por este checkout |
| `make down` | Derruba o Postgres (mantém os dados) |
| `make help` | Lista todos os alvos; os que dependem de algo ainda não presente aparecem como "não disponível" |

> **Estado:** a API serve hoje o painel (`/appointments`, `/handoffs`, `/events`, `/health`) e o build web na mesma origem. O `/chat` (H2), o agente real (G4) e a integração Flutter + API (F5) são tickets à parte; `make doctor` e `make demo` já cobrem o caminho da gravação.

Porta em uso? `make demo DEMO_PORT=8001`.

**Ctrl+C / SIGTERM encerra em poucos segundos**, mesmo com o painel ou o chat abertos: `make demo`/`make demo-scripted` sobem o uvicorn com `--timeout-graceful-shutdown 2`, que força o fechamento de qualquer stream SSE pendurado (`/events`, `/chat`) passados 2s — nunca precisa de `kill -9`. Efeito colateral intencional: um turno de `/chat` ainda em andamento nesse instante é cortado (a resposta do agente não chega ao cliente), mas qualquer efeito já commitado (agendamento, transferência) continua valendo — o shutdown do processo tem prioridade sobre esperar o agente terminar.

## Como gravar

1. `make doctor` até aparecer `OK`. Ele confere Docker, banco, base de conhecimento, modelo de embeddings, chave presente, relógio fixo (`NOW`), build web, portas, varredura de segredos nos arquivos versionados e que nada na tela cite a versão do modelo. **Ele nunca imprime o valor de uma chave.**
2. `make reset-demo && make ingest` para começar do estado limpo, depois `make demo`. Abra **<http://127.0.0.1:8000/?picker=off>**: o `?picker=off` esconde o seletor "Idioma da interface" e deixa o cabeçalho em inglês como na gravação. Sem ele o seletor aparece no cabeçalho. Para gravar a interface em português ou espanhol, use `?ui=pt-BR` ou `?ui=es` (combinável: `?ui=es&picker=off`); detalhes em `frontend/README.md`.
3. Ensaie o fluxo de 5 a 6 mensagens (seção 3 da spec) **3 vezes seguidas** e confira que o resultado é o mesmo.
4. Cena dos evals, no terminal: `make evals`.
5. Antes de apertar gravar: nenhuma chave, token ou ID de conta visível na tela, e notificações do celular desligadas.
6. No vídeo, diga **"demo with fictional data"**.

## Um banco por worktree

O Postgres do compose (contêiner e volume) é um só, compartilhado. O que é **por checkout** é o banco dentro dele:

| Checkout | Banco | Observação |
|---|---|---|
| Principal (o da gravação) | o do `.env` (`barber_house`) | estável |
| Cada `git worktree` | `<banco padrão>_<nome do diretório>` (ex.: `barber_house_feat_x`) | criado com as extensões por `make up` / `make db-ensure` |

O make exporta `DATABASE_URL` (e `EVAL_DATABASE_URL` / `TEST_DATABASE_URL`, se estiverem no `.env`) já com o banco do checkout; migrate, seed, ingest, flow, evals, demo e pytest usam esse banco. As URLs de eval e de teste ganham os sufixos `_eval` e `_test`, e são criadas junto. `make reset-demo` num worktree **nunca** afeta o banco de outro. Opções: `DB_NAME=x` força o nome, `DB_PER_WORKTREE=0` usa o `.env` como está. O `make doctor` mostra o banco em uso e avisa se um worktree aponta para o padrão compartilhado.

Reset exige confirmação (e o nome do banco é validado, `[a-z0-9_]` até 63 caracteres, antes de qualquer SQL; `make db-test` cobre isso sem Docker): sem digitar o nome do banco (ou sem `FORCE=1` fora de um terminal), nada é apagado.

## Variáveis do `.env` que importam

| Variável | Para quê |
|---|---|
| `AGENT_MODE` | `scripted` (fluxo roteirizado, sem modelo) ou `real` (agente com Claude). A gravação usa `real` |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_MODEL` | Obrigatórias com `AGENT_MODE=real`. Só no `.env`; o `make doctor` confere a presença sem exibir o valor, e a versão do modelo nunca aparece na tela |
| `LLM_BACKEND` | `anthropic` (padrão — SDK direto da Anthropic) ou `langchain` (`ChatAnthropic`/`langchain-anthropic`, atrás do mesmo port `LlmClient`). O padrão só muda com confirmação explícita do usuário. **Rollback:** se uma versão futura rodar com `langchain` e algo regredir, `LLM_BACKEND=anthropic` no `.env` volta ao SDK direto sem mudar código — só a variável de ambiente e um restart/redeploy do processo (do container, em deploy no Coolify) — os dois adaptadores (e seus testes) ficam no repo por design, não é um modo de transição a apagar depois (decisão L6, #65) |
| `NOW` | Relógio fixo, **ISO 8601 com fuso**; o backend recusa `NOW` sem fuso. Valor da gravação: `2026-06-18T13:00:00-07:00` com `BUSINESS_TZ=America/Phoenix` (o do `.env.example` e do contrato em `contracts/fixtures/README.md`, fonte única); o `make doctor` dá FAIL se divergir. Faz "amanhã à tarde" e a regra das 2 horas darem o mesmo resultado em qualquer dia |
| `DATABASE_URL` | Banco do demo |
| `EVAL_DATABASE_URL` | Banco **isolado e descartável** dos evals ao vivo (`make evals`). **Nunca** igual a `DATABASE_URL`: os evals truncam o banco. O doctor avisa se faltar e falha se for o mesmo banco |
| `TEST_DATABASE_URL` | Banco **isolado e descartável** dos testes de integração (`make test`, pacote `tests/integration/`). Sem ela, a integração é **pulada** (os unitários rodam normais); com ela, o nome do banco precisa terminar em `_test` e nunca pode ser `barber_house` — os testes fazem `TRUNCATE` a cada caso. **Limite conhecido:** a trava só confere o nome do banco na URL, não host nem porta — um nome `_test` em qualquer servidor passa; a proteção real contra o banco compartilhado é o nome, não o endereço |
| `LOG_LEVEL` | Opcional, só para depurar. `make evals` mostra por padrão só o relatório passou/não passou (sem o JSON de cada turno); `LOG_LEVEL=DEBUG make evals` traz os logs de volta |
| `RATE_LIMIT_PER_MINUTE` / `RATE_LIMIT_PER_DAY` | Teto por IP de `POST /chat` (SEC1, #55) — defesa de custo, já que cada turno em `AGENT_MODE=real` gasta a chave Anthropic. Padrões `8`/`200` sem configurar nada |
| `TRUSTED_PROXY_HOPS` | Quantos saltos de proxy reverso confiável (Traefik/Coolify) há antes deste processo. `0` (padrão, sem proxy) usa o IP direto da conexão TCP; atrás de um Traefik (deploy público, CF1/#56) use `1` — sem isso, o cliente pode forjar `X-Forwarded-For` e burlar o rate limit |
| `PANEL_API_TOKEN` | Token (`Authorization: Bearer <token>`) exigido em `GET /appointments`, `/handoffs` e `/events`; `/health` e `/chat` continuam públicos. Vazio (padrão) = painel sem guarda, só para dev/teste local. **O painel Flutter (SPA web) não manda este token** — embuti-lo no build o deixaria visível em texto puro no JS compilado; ele protege só acesso direto à API. Proteger o painel no navegador é tarefa do Traefik no CF1 (#56), restringindo só os caminhos do painel |

**Determinismo:** o modelo é chamado sem `temperature` e sem `effort` (o modelo configurado rejeita `effort`). A estabilidade do fluxo vem do prompt, do relógio fixo, do seed idempotente e de evals que afirmam **comportamento** (ferramenta e argumentos, recusa, resposta ancorada), não texto exato.

## Desenvolvimento

```bash
make lint typecheck test   # backend: ruff + import-linter, mypy --strict, pytest (integração pulada sem TEST_DATABASE_URL)
make web-analyze web-test  # frontend: dart format + flutter analyze, testes
make evals                 # evals
make ask-kb Q="how much is a haircut?"   # retrieval sem LLM: trechos, scores, decisão
```

Mais detalhes em `backend/README.md`, `frontend/README.md` e `docs/arquitetura-demo.md`.

## Convenções

- Branch: `feat/<codigo>-<slug>` (ex.: `feat/b1-agendamento`).
- PR sempre com `--base main`, usando o template em `.github/pull_request_template.md`.
- Nenhum segredo no repositório: use `.env` (ignorado) a partir de `.env.example`.
