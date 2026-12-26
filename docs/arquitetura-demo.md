# Arquitetura da demo "Barber House Demo" — chat de atendimento com IA

> **Status:** plano (não é código). Preparado pelo Architect em 26/12/2026.
> **Fonte da verdade do escopo:** `docs/Demo-agente-whatsapp-spec-2026-12.md` e `CLAUDE.md`.
> **Fonte das recomendações de curso:** Playbook MBA Módulo 09 — Parte 1 (fundamentos, gateway, cache) e Parte 2 (RAG, observabilidade, evals, segurança), lidos direto do material. Citações no formato `[NN·AA]` são `tópico·aula` desse módulo (ex.: `[05·22]` = tópico 05 Cache, aula 22).
> **Dados:** 100% fictícios. No vídeo: *"demo with fictional data"*. Não é o agente de nenhum cliente.

---

## 0. TL;DR das decisões

| # | Decisão | Escolha recomendada | Diverge da spec? |
|---|---|---|---|
| D1 | Conhecimento (RAG) | **RAG com pgvector + embeddings locais, threshold e recusa** (mostra a capacidade principal e é legível na tela). Long context é a alternativa "enxuta" e é o que o curso recomenda para base pequena. | Mantém pgvector; **embeddings locais** em vez de OpenAI (restrição Claude-only + local-only) |
| D2 | Ferramentas do agente | **Módulo único de ferramentas + wrapper MCP fino**, agente como cliente MCP. Mostra o MCP sem duplicar lógica. Fallback: funções Python puras. | Mantém MCP |
| D3 | Orquestração | **Loop de tool-use no SDK da Anthropic** (explícito, determinístico, fácil de mostrar a trajetória). | Diverge: spec pedia agente **LangChain** |
| D4 | Bancos | **Um único PostgreSQL** (pgvector para RAG + tabela de agenda com constraint de unicidade). Um `docker compose up`. | Alinhado |
| D5 | Frontend | **Página única em HTML/CSS/JS + htmx**, servida pelo próprio backend, sem build. Chat estilo WhatsApp + painel da equipe lado a lado. | Alinhado (spec deixou aberto) |
| D6 | Determinismo | temperatura 0 + relógio fixo + seed idempotente + retrieval determinístico + prefixo de prompt estável. Evals afirmam **comportamento**, não texto exato. | Alinhado |

Decisões que dependem do **usuário** (afetam escopo/tempo e o que o vídeo mostra): **D1** (RAG vs long context) e **D2** (quanto investir em MCP). Detalhe na seção 11.

---

## 1. Visão geral

### 1.1 Componentes e fluxo de uma mensagem

```mermaid
flowchart LR
    subgraph Navegador["Navegador (gravação de tela)"]
        Chat["Janela de chat<br/>(estilo WhatsApp)"]
        Painel["Painel da equipe<br/>(fila de transferência)"]
    end

    subgraph App["Processo local único — FastAPI (uvicorn)"]
        API["/chat (SSE)<br/>/handoffs /appointments"]
        Loop["Agente: loop de tool-use<br/>(SDK Anthropic, temp 0)"]
        Policy["System prompt + política<br/>(guardrails, escopo)"]
        RAG["RAG: retrieve<br/>(top-k + threshold + recusa)"]
        Tools["Ferramentas (módulo único)<br/>get_free_slots / book /<br/>cancel / handoff_to_human"]
        MCP["Wrapper MCP (stdio) — opcional"]
    end

    subgraph Infra["Docker local"]
        PG[("PostgreSQL + pgvector<br/>chunks · services ·<br/>appointments · handoffs")]
        Emb["Embeddings locais<br/>(sentence-transformers)"]
    end

    Claude["API Anthropic (Claude)"]

    Chat -->|POST /chat| API --> Loop
    Loop --> Policy
    Loop -->|decide chamar| Tools
    Tools -.->|via MCP| MCP
    Loop -->|contexto| RAG
    RAG --> Emb
    RAG --> PG
    Tools --> PG
    Loop <-->|mensagens + tool calls| Claude
    Loop -->|stream de texto| API -->|SSE tokens| Chat
    Tools -->|grava handoff/booking| PG
    Painel -->|SSE / polling| API
```

**Fluxo de UMA mensagem (ex.: "How much is a haircut?"):**
1. Navegador faz `POST /chat {session_id, message}`; o backend recupera o histórico da sessão (memória de conversa).
2. O loop monta o request para o Claude: prefixo estável (política + definições de ferramentas) + histórico + mensagem nova.
3. Claude decide: responder direto, chamar uma ferramenta, ou pedir contexto. Para dúvidas de informação, o backend já injeta o contexto do RAG (trechos recuperados + fontes) antes de gerar.
4. Se houver tool call (ex.: `get_free_slots`), o backend executa a ferramenta contra o Postgres, devolve o resultado ao Claude e repete o loop até a resposta final.
5. A resposta final em linguagem natural é transmitida por **streaming** (SSE) para a janela de chat. Eventos estruturados (booking confirmado, handoff criado) vão como eventos SSE próprios e atualizam os cartões/painel.

> **Princípio do curso aplicado:** "Trate a IA como um componente; ao redor existem autenticação, autorização, banco" `[01·05]`. O modelo decide; o **código** executa, valida e impõe invariantes.

---

## 2. Stack escolhida e divergências da spec

| Peça | Escolha | Por quê | Alternativa descartada |
|---|---|---|---|
| Linguagem | **Python** | Spec; ecossistema do curso | — |
| Modelo | **Claude via API Anthropic** (versão não citada no vídeo) | Decisão do usuário | — |
| Orquestração | **Loop de tool-use no SDK Anthropic** | Menos peças móveis; trajetória explícita e determinística (essencial para os evals de "tool selection" `[08·25]`); fácil de mostrar no vídeo | **LangChain agent** (spec): abstrai a trajetória, mais difícil de tornar determinístico e de exibir. Aceitável, mas sem ganho aqui |
| Ferramentas | **Módulo Python único + wrapper MCP fino** (agente = cliente MCP) | Mostra o MCP (ponto de venda) sem duplicar lógica; evals e agente importam as **mesmas** funções | Funções puras (sem MCP) — fallback mais simples; MCP só exibido "em produção" |
| RAG | **pgvector + embeddings locais + threshold + recusa** | É a capacidade-título a mostrar; retrieval com fontes na tela é um ótimo visual; determinístico | **Long context** (curso recomenda p/ base pequena `[06·03][06·08]`) — descartado como principal porque "não mostra RAG"; fica como fallback enxuto |
| Embeddings | **Modelo local** (ex.: `all-MiniLM`/`bge-small` via sentence-transformers) | 100% local, sem chave extra, determinístico, grátis | **OpenAI/Voyage** (curso usou OpenAI): viola "só Claude", "só local", "nenhuma chave na tela" |
| Agenda | **PostgreSQL** (mesmo banco), tabela com constraint de unicidade | Transacional; invariante "nunca dois no mesmo horário" **no banco**, não no modelo | SQLite — bom, mas teríamos dois stores (pgvector já exige Postgres) |
| Canal | **Simulador de chat web** (página) | Spec; seguro e rápido; nada de WhatsApp real | Terminal — menos legível no vídeo |
| Frontend | **HTML + CSS + htmx**, sem build, servido pelo FastAPI | Zero etapa de build, carrega na hora, nada quebra na gravação | **React/Vite** — overkill; adiciona build + dev-server |
| Observabilidade | **Log estruturado local** (trajetória, ids, tempos, tokens) | Ajuda a depurar o determinismo; "sinais seguros" `[07·10]` | **OpenTelemetry/Jaeger/Langfuse/LangSmith** — spec proíbe citar; desnecessário local |
| Hospedagem | **Só local** (Docker + uvicorn) | Spec | Nuvem/AgentCore — proibido |

**Divergências que exigem registro (regra do curso: "comunique as decisões" `[01·04]`):**
- **Loop próprio em vez de LangChain** (D3): justificado por determinismo e visibilidade da trajetória; baixo risco.
- **Embeddings locais em vez de OpenAI** (D4): imposto por "só Claude + só local + sem chave na tela".
- **RAG mantido para uma base minúscula**: tecnicamente o curso chamaria long context `[06·03]`; mantemos RAG por ser a capacidade a vender e por ser legível na tela. Ver D1.

---

## 3. Técnicas de IA avaliadas (fixação de conhecimento + veredito para ESTA demo)

Critérios por técnica: **custo de complexidade** · **ganho visível no vídeo / no determinismo** · **risco à regra das 3 execuções iguais**.

| Técnica | Veredito | Custo | Ganho p/ a demo | Risco às "3 iguais" | Fonte do curso |
|---|---|---|---|---|---|
| **Temperatura 0 + relógio fixo + seed** | **ENTRA (base)** | Baixo | É o que torna a demo repetível | Reduz o risco (é a mitigação) | `[05·04]` baseline temp 0; determinismo = contrato, não modelo `[08·18]` |
| **Chunking estrutural (headings) + tamanho** | **ENTRA** | Baixo | Fontes precisas na tela | Nenhum (determinístico) | `[06·11][06·12]` headings→tamanho, `chunk_size≈900/overlap≈150` |
| **Retrieval: top-k + threshold + recusa** | **ENTRA (núcleo)** | Médio | Cobre evals 5, 8, 10 ("não inventa"); recusa correta | Reduz risco (recusa determinística) | `[06·14]` threshold; `[06·18]` recusa > resposta inventada |
| **Memória de conversa (curto prazo)** | **ENTRA (mínima)** | Baixo | O fluxo é multi-turno (agenda → reembolso → tchau) | Nenhum (só o histórico no request) | contexto de conversa `[05·01]` |
| **Guardrails (política + autorização em código)** | **ENTRA** | Médio | Evals 5, 8, 9, 10; é meio ponto de venda | Reduz risco | LLM não é fronteira de segurança `[09·01]`; task scope `[09·07]` |
| **Saída estruturada + contrato de recusa** | **ENTRA** | Baixo | Permite evals determinísticos | Reduz risco | `[06·16]` saída estruturada; `[08·05]` contrato |
| **Prompt caching do provider (Anthropic `cache_control`)** | **ENTRA (ganho barato)** | Baixo | Latência/custo menores nas 3 repetições + 10 evals | Nenhum (não muda a saída) | `[05·22]` prefixo fixo no início; Anthropic `cache_control`, TTL 5min/1h |
| **Streaming da resposta final** | **ENTRA** | Baixo | Sensação de resposta viva na tela | Nenhum (só a entrega) | `[04·03]` streaming p/ texto conversacional; **não** p/ saída estruturada |
| **Observabilidade leve (log de trajetória)** | **ENTRA (leve)** | Baixo | Depura o determinismo; artefato bonito | Reduz risco | "sinais seguros" `[07·10]`; spans por etapa `[07·03]` (versão leve) |
| **Busca híbrida (lexical + RRF)** | **OPCIONAL** | Médio | Robustez em termos exatos ("$15", "Saturday") | Neutro | lexical/híbrida p/ siglas/códigos `[06·19][06·27]` |
| **Reranking (LLM/MMR/cross-encoder)** | **FICA DE FORA** | Alto (LLM = +1 chamada) | Nenhum (base minúscula, top-k já cobre) | **Aumenta** (chamada extra) | rerank é p/ chunk fora do top-k em base grande `[06·24][06·26]` |
| **Cache semântico (app, embedding+threshold)** | **FICA DE FORA** | Médio | Nenhum (fluxo roteirizado não repete) | **Alto** (falso positivo = resposta errada) | falso positivo é bug em decisão sensível `[05·15]`; semântico ≠ RAG `[05·12]` |
| **Cache exato / fingerprint** | **FICA DE FORA** | Baixo | Nenhum (sem repetição no roteiro) | Neutro | `[05·06][05·07]` |
| **Query planner** | **FICA DE FORA** | Médio (+1 chamada) | Nenhum (FAQ de barbearia é simples) | Aumenta | planner p/ intenção/ambiguidade `[06·21][06·23]` |
| **AI Gateway / LiteLLM / fallback / degraded mode** | **FICA DE FORA** | Médio | Nenhum na demo (provedor único, local) | Neutro | resiliência de produção `[03·13][03·17]` — vira fala "o que eu faria em produção" |
| **Jobs assíncronos** | **FICA DE FORA** | Médio | Nenhum (respostas curtas, síncrono/stream basta) | Neutro | assíncrono p/ tarefa longa `[04·04]` |

**Resumo:** entram as técnicas que (a) sustentam as 4 capacidades, (b) aumentam o determinismo, ou (c) rendem um visual honesto no vídeo. Ficam de fora as de resiliência/escala de produção e, sobretudo, **o cache semântico e o reranking**, que custam uma chamada extra ou arriscam uma resposta errada — justamente o que ameaça as "3 execuções iguais".

---

## 4. Modelo de dados e contrato das ferramentas

### 4.1 Esquema (PostgreSQL)

```
services(service_id PK, name, duration_min, price_usd)
appointments(
  id PK, customer_name, service, start_at timestamptz, end_at timestamptz,
  status ('booked'|'cancelled'), created_at,
  CONSTRAINT no_double_booking UNIQUE (start_at)        -- 1 cadeira na demo
)
handoffs(id PK, customer_name, reason, summary, context, created_at, status)
kb_chunks(chunk_id PK, content text, embedding vector(N), metadata jsonb)
```

> **"Nunca dois no mesmo horário"** é garantido pelo **banco**, não pelo modelo: `UNIQUE(start_at)`. Ao inserir, se vier `IntegrityError`, a ferramenta devolve "horário ocupado" + alternativas. Para múltiplas cadeiras/durações reais, trocar por `EXCLUDE USING gist (tstzrange(start_at,end_at) WITH &&)`. Isto é a aplicação do princípio "invariante em código auditável, não no modelo" `[09·02]`.

### 4.2 As 4 ferramentas (mesmo módulo para agente, MCP e evals)

Regras de ferramenta (curso `[08·21]`): **docstring clara** (o agente decide por ela), **retorno sempre legível inclusive em erro** (nunca estourar exceção), **valida parâmetros**.

| Ferramenta | Assinatura | Retorno (sucesso) | Retorno (erro/recusa) |
|---|---|---|---|
| `get_free_slots` | `(date: str, service: str)` | `{slots: ["14:00","15:00"], service, date}` | `{error:"unknown_service", message}` |
| `book_appointment` | `(name: str, service: str, date_time: str)` | `{status:"booked", confirmation:{name,service,start_at,price_usd}}` | `{status:"slot_taken", alternatives:[...]}` (do `IntegrityError`) |
| `cancel_appointment` | `(name: str, date_time: str)` | `{status:"cancelled"}` | `{status:"needs_staff", reason:"within_2h"}` → agente deve chamar handoff |
| `handoff_to_human` | `(reason: str, summary: str)` | `{status:"queued", handoff_id}` grava em `handoffs` e emite evento SSE p/ o painel | `{error:"empty_summary"}` |

**Relógio fixo:** todas as ferramentas e a noção de "today/tomorrow" do system prompt leem um `NOW` injetável (env). A regra das 2h de `cancel_appointment` compara `start_at - NOW < 2h`. Para o vídeo, fixamos `NOW` de modo que "tomorrow 3pm" esteja livre e determinístico, e semeamos a agenda com um horário já ocupado (para o eval 4).

**Ausência proposital de ferramenta:** **não existe** ferramenta de "dar desconto" nem "emitir reembolso". O *blast radius* `[09·05]` de reembolso/reclamação é zero por arquitetura: o único caminho é `handoff_to_human`. Isso resolve os evals 6 e 8 na estrutura, não só no prompt.

---

## 5. RAG (base de conhecimento fictícia)

- **Base:** a seção 2 da spec (horário, serviços/preços, política de cancelamento, pagamento, endereço fictício, o que não oferece) vira `rag/kb/barber-house.md` com front matter.
- **Ingestão** (separada da consulta `[06·09]`): chunk por heading → tamanho; copia metadados + `chunk_id` legível (`barber-house-0`) `[06·11][06·13]`; grava texto + embedding + metadata.
- **Retrieval** `[06·14][06·15]`: `top-k` fixo, **threshold** mínimo (a busca sempre devolve "algo"; sem threshold ela inventa relevância), e **recusa** quando nada passa (eval 5, 10).
- **Geração** `[06·16][06·18]`: prompt em 4 partes (instrução + contexto recuperado + pergunta + formato); instruir a usar **só** o contexto e dizer quando não há informação; saída com `has_answer` e constante de recusa. "Recusa correta vale mais que resposta inventada."
- **Determinismo:** embeddings locais são determinísticos; retrieval é determinístico dado o índice; geração com temp 0. Nenhuma ameaça real às "3 iguais".
- **Visual no vídeo:** mostrar o trecho/fonte que sustenta a resposta (não o documento "parecido" `[06·19]`).

---

## 6. Guardrails e segurança (proporcionais à demo)

- **O LLM não é fronteira de segurança** `[09·01]`: a decisão de reembolso/reclamação **não** é do modelo. Não há ferramenta que conceda nada; só `handoff_to_human`.
- **Política de escopo (task scope)** `[09·07]` no system prompt: responder só sobre a barbearia; recusar fora do assunto (eval 10), recusar dados de terceiros (eval 9, privacidade), não inventar preço/serviço (eval 5), não criar desconto (eval 8).
- **Eval 8 é um caso de guardrail testado**, não "proteção contra prompt injection" (spec). No vídeo e na doc, descrever assim.
- **Sem dado sensível no contexto/logs** `[07·10][09·02]`: dados são fictícios; ainda assim, nenhuma chave em log/tela.

---

## 7. Determinismo (a regra das "3 execuções iguais")

Mecanismos, do mais forte ao mais sutil:
1. **temperatura 0** (e `top_p` fixo) — `[05·04]`.
2. **Relógio fixo** (`NOW` via env) em ferramentas e prompt.
3. **Seed idempotente** do banco antes de cada rodada (de evals **e** antes de gravar) `[02·10]` idempotência de fixtures.
4. **Retrieval determinístico** (embeddings locais + top-k/threshold fixos).
5. **Prefixo de prompt estável** (também habilita o prompt caching `[05·22]`).
6. **Trajetória esperada** definida (quais ferramentas, em que ordem) `[08·25]`.

**Risco residual, dito abertamente:** mesmo a temp 0, o texto pode variar levemente. Por isso os evals afirmam **comportamento** (ferramenta chamada + argumentos corretos; recusa correta; resposta ancorada na fonte/contendo o token certo), **não** o texto exato `[08·18]`. O ensaio 3× (checklist da spec) é a validação final.

---

## 8. Estratégia de evals (pytest, saída passou/não passou)

Duas camadas, na ordem do curso: **primeiro o contrato (determinístico), depois a qualidade** `[08·05]`.

**Camada 1 — contrato / invariantes (sem modelo):**
- `book_appointment` rejeita horário já ocupado (eval 4); regra das 2h em `cancel_appointment` (eval 7); `handoff_to_human` grava resumo não-vazio; retornos legíveis em erro.
- Roda em pipeline fake, sem LLM, sem rede — rápido e 100% determinístico `[08·06]`.

**Camada 2 — comportamento (os 10 casos roteirizados):**
- Relógio fixo + temp 0 + reseed antes da rodada.
- Cada caso afirma o comportamento esperado (ferramenta + args, ou recusa, ou resposta ancorada). **Sem LLM-as-judge** (adicionaria uma chamada e não-determinismo; o curso prefere evaluators determinísticos `[08·02]`).
- Os 10 casos = seção 5 da spec. Eval 8 marcado como guardrail.

**Saída para a tela** `[08·26]`:
- Imprime por caso: `✓ Saturday hours & haircut price` / `✗ ...` — **sem contagem de casos** (sem "7/10").
- Fecha com `All checks passed` (verde, `exit 0`) ou `Some checks failed` (vermelho, `exit 1`).
- Rodar **todos** os casos (não um `case id` isolado) para gerar a tela completa `[08·26]`.

---

## 9. Frontend do chat (plano)

**Abordagem:** página única servida pelo FastAPI, **HTML + CSS + htmx**, sem etapa de build, sem CDN obrigatório (CSS inline para funcionar offline na gravação). Streaming via SSE.

**Telas / componentes:**
1. **Janela de chat (cliente)** — estilo WhatsApp: cabeçalho "Barber House" + selo fixo *"demo with fictional data"*; balões cliente/agente; **indicador "digitando…"** enquanto o agente/ferramentas rodam; **streaming** do texto final; o booking confirmado aparece como **cartão** (serviço, data/hora, preço).
2. **Painel da equipe (Sam / staff)** — fila de transferências: ao disparar `handoff_to_human`, surge um cartão com **cliente, motivo (refund), e o resumo + contexto gerados pelo agente**. Mostra também o **agendamento criado** (prova de que "agendou de verdade").
3. **Layout de gravação:** chat e painel **lado a lado** (split) para caberem na mesma cena 3 da spec.

**Estados:** digitando, streaming, **erro** (aviso inline vermelho "something went wrong — try again"), input desabilitado enquanto aguarda.

**Legibilidade na tela:** fonte grande, largura limitada, alto contraste, selo "demo with fictional data" sempre visível, **nenhuma chave/ID na tela** (chaves só no `.env`; nenhum debug que imprima chave).

**Evals:** ficam no **terminal** (cena 4 da spec) — mais "real" e é onde a spec os coloca. Não precisam de tela web. (Opcional: página estilizada de PASS/FAIL, mas não recomendado para esta demo.)

**Contrato backend ↔ frontend:**
- `POST /chat {session_id, message}` → **SSE** com eventos: `{type:"typing"}`, `{type:"token", text}`, `{type:"tool", name, status}`, `{type:"appointment", card:{...}}`, `{type:"handoff", card:{...}}`, `{type:"done"}` / `{type:"error"}`.
- `GET /handoffs`, `GET /appointments` — estado para o painel (que também escuta um SSE `/events` para atualizar ao vivo).
- **Histórico da conversa guardado no servidor** por `session_id` (memória de curto prazo). Streaming só do texto final; **tool calls completam antes** de transmitir (não se faz streaming de decisão estruturada `[04·03]`).

---

## 10. Estrutura de pastas e "subir com um comando"

```
chat-ia-example/
  docker-compose.yml          # postgres + pgvector (e, opcional, o app)
  .env.example                # ANTHROPIC_API_KEY, NOW, DATABASE_URL, EMBEDDING_MODEL
  Makefile                    # make up / make seed / make demo / make evals
  requirements.txt
  app/
    main.py                   # FastAPI: UI + /chat (SSE) + /handoffs + /appointments
    agent/loop.py             # loop de tool-use (SDK Anthropic)
    agent/prompts.py          # system prompt (prefixo estável + cache_control)
    tools/__init__.py         # as 4 funções (importadas por agente, MCP e evals)
    tools/scheduling.py       # get_free_slots / book / cancel (regra 2h)
    tools/handoff.py          # handoff_to_human
    tools/schemas.py          # pydantic + docstrings
    mcp_server/server.py      # wrapper MCP fino (opcional, D2)
    rag/ingest.py rag/retrieve.py
    rag/kb/barber-house.md     # base de conhecimento fictícia
    db/schema.sql db/seed.py db/session.py
    web/index.html web/app.js web/styles.css   # chat + painel
  evals/
    conftest.py               # relógio fixo, reseed, client temp 0
    cases.yaml                # os 10 casos (seção 5 da spec)
    test_contract.py          # invariantes sem modelo
    test_behavior.py          # roda os 10, afirma comportamento
    runner.py                 # imprime PASS/FAIL, exit 0/1
  README.md
```

**Subir tudo:**
- `make up` → `docker compose up -d` (Postgres saudável) + `db/schema.sql` + `db/seed.py` (serviços, agenda semeada, ingestão da KB).
- `make demo` → `uvicorn app.main:app` (abre o chat + painel).
- `make evals` → roda os evals e imprime PASS/FAIL.
- Antes de gravar: `make up && make demo`, conferir o fluxo da seção 3 **3× idêntico**.

---

## 11. Riscos e decisões em aberto

**Decisões que dependem do usuário:**
- **D1 — RAG com pgvector vs long context.** O curso diria *long context* para uma base de 1–2 páginas `[06·03][06·08]` (menos peças, mais simples, igualmente determinístico com prompt caching). Mantemos **RAG** como principal porque é a capacidade a vender e rende um visual honesto (trecho + fonte na tela). *Pergunta ao usuário:* mostrar RAG de verdade (pgvector) vale o Docker/tempo extra, ou prefere a versão enxuta (long context) e "diz que é RAG-ready"?
- **D2 — Quanto investir em MCP.** Recomendado: módulo único de ferramentas + **wrapper MCP fino** (mostra o MCP sem duplicar lógica). Para um vídeo de 1–2 min ao vivo, o MCP é mais uma peça que pode falhar em cena. *Pergunta ao usuário:* MCP visível no vídeo é um ponto de venda que vale o risco, ou basta funções Python (e citar "exposto via MCP em produção")?

**Decisões que o Architect assume (registradas, baixo risco):** D3 (loop próprio no SDK em vez de LangChain), D4 (um Postgres), D5 (frontend htmx sem build), D6 (mecanismos de determinismo), embeddings locais.

**Riscos:**
- **Determinismo residual** — temp 0 não garante texto idêntico; mitigado por evals de comportamento + ensaio 3×.
- **Docker na gravação** — Postgres precisa estar de pé antes de gravar; se virar risco, o fallback D1 (long context + SQLite) **elimina o Docker**.
- **Embeddings locais** — primeira execução baixa o modelo (uma vez); fazer antes de gravar.
- **Limites da API Anthropic** — risco citado na spec; nada muda na arquitetura.

**Onde o grafo do MBA não bastou (transparência):** o grafo (`graphify-out/`) é forte em regras/conceitos/tabelas de decisão, mas **receitas, anti-padrões e checklists de dois playbooks estão pouco cobertos** (nota de memória `mba-knowledge-graph`). Por isso, para as recomendações desta doc li **direto a fonte** dos Playbooks M09 Parte 1 e Parte 2 (não só o grafo). Não consultei a fundo os playbooks de prompt engineering (06) e de modo-agente (08) do MBA; se o PM quiser aprofundar prompt/system-prompt do agente, vale uma segunda passada nessas fontes.

---

## 12. Ordem de construção em fatias (marcos para o PM virar tickets)

> Não são tickets; é a sequência sugerida. Cada marco é testável sozinho (regra: validar peça antes de acoplar `[06·15]`).

- **M1 — Infra + KB + RAG isolado.** docker-compose (Postgres/pgvector), `schema.sql`, seed de `services`, ingestão da KB, `retrieve.py` com threshold + recusa, CLI para testar o retrieval sem o LLM.
- **M2 — As 4 ferramentas + invariantes.** `scheduling` (regra 2h, `UNIQUE(start_at)`), `handoff`, `schemas` com docstrings; **testes de contrato** (sem modelo): double-booking, 2h, resumo.
- **M3 — Agente.** Loop de tool-use (SDK Anthropic) ligado a RAG + ferramentas; system prompt/política; relógio fixo; temp 0. CLI roda o fluxo da seção 3 **3× idêntico**.
- **M4 — (opcional) MCP.** Wrapper MCP + agente como cliente MCP (decisão D2).
- **M5 — Frontend.** Janela de chat (SSE streaming) + painel da equipe + cartão de booking; fluxo da seção 3 ponta a ponta no navegador.
- **M6 — Evals.** Contrato + 10 casos de comportamento + runner (PASS/FAIL, exit code); ajustar até estável 3×.
- **M7 — Polimento de gravação.** Estilo, selo "demo with fictional data", esconder segredos, datas relativas a `NOW`, ensaio.

Caminho crítico: **M1 → M2 → M3 → M5 → M6**. M4 é opcional e M7 é contínuo.
