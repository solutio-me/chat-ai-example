# Arquitetura da demo "Barber House Demo" — chat de atendimento com IA

> **Status:** plano (não é código). Preparado pelo Architect em 26/12/2026. Revisado em 26/12/2026 (A0 — frontend Flutter Web + contrato congelado).
> **Fonte da verdade do escopo:** `docs/Demo-agente-whatsapp-spec-2026-12.md` e `CLAUDE.md`.
> **Plano de execução (tickets/ondas):** `docs/plano-execucao-paralela.md`.
> **Contrato da API (congelado):** `docs/api-contract.md` + `contracts/fixtures/` (golden files).
> **Fonte das recomendações de curso:** Playbook MBA Módulo 09 — Parte 1 (fundamentos, gateway, cache) e Parte 2 (RAG, observabilidade, evals, segurança), lidos direto do material. Citações no formato `[NN·AA]` são `tópico·aula` desse módulo (ex.: `[05·22]` = tópico 05 Cache, aula 22).
> **Dados:** 100% fictícios. No vídeo: *"demo with fictional data"*. Não é o agente de nenhum cliente.

---

## 0. TL;DR das decisões

| # | Decisão | Escolha | Diverge da spec? |
|---|---|---|---|
| D1 | Conhecimento (RAG) | **DECIDIDA: RAG com pgvector + embeddings locais, threshold e recusa.** Mostra a capacidade principal e é legível na tela. | Mantém pgvector; **embeddings locais** em vez de OpenAI (restrição Claude-only + local-only) |
| D2 | Ferramentas do agente | **DECIDIDA: módulo único de ferramentas + wrapper MCP fino**, agente como cliente MCP. Opcional na ordem de construção (não bloqueia a gravação). | Mantém MCP |
| D3 | Orquestração | **Loop de tool-use no SDK da Anthropic** (explícito, determinístico, fácil de mostrar a trajetória). | Diverge: spec pedia agente **LangChain** |
| D4 | Bancos | **Um único PostgreSQL** (pgvector para RAG + agenda com constraint de não-sobreposição). Um `docker compose up`. | Alinhado |
| D5 | Frontend | **DECIDIDA: Flutter Web** (build estático servido pelo FastAPI na mesma origem). Chat estilo WhatsApp + painel da equipe. | Diverge da versão anterior do doc (htmx); a spec deixou o canal aberto |
| D6 | Determinismo | temperatura 0 + relógio fixo + seed idempotente + retrieval determinístico + prefixo de prompt estável. Evals afirmam **comportamento**, não texto exato. | Alinhado |
| D7 | Backend | **Clean Architecture** (domain / application / infrastructure / interfaces; ports como `typing.Protocol`; dependência só para dentro). | Novo (pedido pelo processo de revisão) |
| D8 | Python / embeddings | **Python 3.12** fixado; embeddings via **fastembed (ONNX)** com `BAAI/bge-small-en-v1.5` (384 dims). | Novo (resolve wheels de ML e "só local") |

As duas decisões que dependiam do usuário (D1 e D2) estão **fechadas** (26/12). Nada mais depende do usuário para começar a construir.

---

## 1. Visão geral

### 1.1 Componentes e fluxo de uma mensagem

```mermaid
flowchart LR
    subgraph Navegador["Navegador / Chrome (gravação de tela)"]
        Flutter["App Flutter Web (CanvasKit)<br/>Tela de chat (estilo WhatsApp)<br/>+ Painel da equipe"]
    end

    subgraph App["Processo local único — FastAPI (uvicorn)"]
        Static["Serve frontend/build/web<br/>(mesma origem)"]
        API["/chat (SSE) · /events (SSE)<br/>/handoffs /appointments /health"]
        Loop["Agente: loop de tool-use<br/>(SDK Anthropic, temp 0)"]
        Policy["System prompt + política<br/>(guardrails, escopo)"]
        RAG["RAG: retrieve<br/>(top-k + threshold + recusa)"]
        Tools["Ferramentas (módulo único)<br/>get_free_slots / book /<br/>cancel / handoff_to_human"]
        Bus["Barramento de eventos<br/>(EventPublisher, em processo)"]
        MCP["Wrapper MCP (stdio) — opcional"]
    end

    subgraph Infra["Docker local"]
        PG[("PostgreSQL + pgvector<br/>kb_chunks · services ·<br/>appointments · handoffs")]
        Emb["Embeddings locais<br/>(fastembed / ONNX)"]
    end

    Claude["API Anthropic (Claude)"]

    Flutter -->|GET build/web| Static
    Flutter -->|POST /chat| API --> Loop
    Loop --> Policy
    Loop -->|decide chamar| Tools
    Tools -.->|via MCP| MCP
    Loop -->|contexto| RAG
    RAG --> Emb
    RAG --> PG
    Tools --> PG
    Loop <-->|mensagens + tool calls| Claude
    Loop -->|stream de texto| API -->|SSE tokens| Flutter
    Tools -->|grava booking/handoff| PG
    Tools -->|publica evento| Bus --> API
    Flutter -->|GET /events SSE| API
```

**Fluxo de UMA mensagem (ex.: "How much is a haircut?"):**
1. O app Flutter faz `POST /chat {session_id, message}`; o backend recupera o histórico da sessão (memória de conversa, via `ConversationStore`).
2. O loop monta o request para o Claude: prefixo estável (política + definições de ferramentas) + histórico + mensagem nova.
3. Claude decide: responder direto, chamar uma ferramenta, ou pedir contexto. Para dúvidas de informação, o backend já injeta o contexto do RAG (trechos recuperados + fontes) antes de gerar.
4. Se houver tool call (ex.: `get_free_slots`), o backend executa a ferramenta contra o Postgres, devolve o resultado ao Claude e repete o loop até a resposta final.
5. A resposta final em linguagem natural é transmitida por **streaming** (SSE) para a tela de chat. Eventos estruturados (booking confirmado, handoff criado) vão como eventos SSE próprios (`appointment`, `handoff`) e atualizam os cartões; o painel da equipe os recebe ao vivo por `GET /events`.

> **Princípio do curso aplicado:** "Trate a IA como um componente; ao redor existem autenticação, autorização, banco" `[01·05]`. O modelo decide; o **código** executa, valida e impõe invariantes.

---

## 2. Stack escolhida e divergências da spec

| Peça | Escolha | Por quê | Alternativa descartada |
|---|---|---|---|
| Linguagem (backend) | **Python 3.12** (fixa) | Spec; wheels de ML maduras em 3.12 (o `python3` do sistema é 3.15.2, sem wheels garantidas). Gerenciador `uv` | 3.13 (wheels podem atrasar); 3.15 (inviável p/ ML) |
| Modelo | **Claude via API Anthropic** (versão não citada no vídeo) | Decisão do usuário | — |
| Orquestração | **Loop de tool-use no SDK Anthropic** | Menos peças móveis; trajetória explícita e determinística (essencial para os evals de "tool selection" `[08·25]`); fácil de mostrar no vídeo | **LangChain agent** (spec): abstrai a trajetória, mais difícil de tornar determinístico e de exibir. Aceitável, mas sem ganho aqui |
| Arquitetura backend | **Clean Architecture** (domain/application/infrastructure/interfaces; ports `Protocol`) | Dependência só para dentro; permite paralelismo contra interfaces com fakes em memória; testável sem Docker | Camada única "serviço gordo" — mais rápido de escrever, impossível de paralelizar em tickets |
| Ferramentas | **Módulo Python único + wrapper MCP fino** (agente = cliente MCP) | Mostra o MCP (ponto de venda) sem duplicar lógica; evals e agente importam as **mesmas** funções | Funções puras (sem MCP) — fallback mais simples; MCP só exibido "em produção" |
| RAG | **pgvector + embeddings locais + threshold + recusa** | É a capacidade-título a mostrar; retrieval com fontes na tela é um ótimo visual; determinístico | **Long context** (curso recomenda p/ base pequena `[06·03][06·08]`) — descartado como principal porque "não mostra RAG" |
| Embeddings | **fastembed (ONNX)**, `BAAI/bge-small-en-v1.5`, 384 dims | 100% local, sem chave extra, determinístico, grátis; ONNX é **mais leve** que PyTorch (download menor, cold start rápido, sem CUDA), importa para a gravação | **sentence-transformers (PyTorch)**: funciona, mas arrasta PyTorch (pesado); **OpenAI/Voyage**: viola "só Claude", "só local", "nenhuma chave na tela" |
| Agenda | **PostgreSQL** (mesmo banco), constraint de **não-sobreposição** | Transacional; invariante "nunca dois no mesmo horário" **no banco**, respeitando durações diferentes | SQLite — bom, mas teríamos dois stores (pgvector já exige Postgres) |
| Canal | **Simulador de chat web** (app Flutter) | Spec; seguro e rápido; nada de WhatsApp real | Terminal — menos legível no vídeo |
| Frontend | **Flutter Web** (CanvasKit, build estático), servido pelo FastAPI | Decisão do usuário; app único para chat + painel; QA no navegador integrado | **React/Vite** ou **htmx** — descartados pela decisão D5 |
| Observabilidade | **Log estruturado local** (trajetória, ids, tempos, tokens) | Ajuda a depurar o determinismo; "sinais seguros" `[07·10]` | **OpenTelemetry/Jaeger/Langfuse/LangSmith** — spec proíbe citar; desnecessário local |
| Hospedagem | **Só local** (Docker + uvicorn) | Spec | Nuvem/AgentCore — proibido |

**Divergências que exigem registro (regra do curso: "comunique as decisões" `[01·04]`):**
- **Loop próprio em vez de LangChain** (D3): justificado por determinismo e visibilidade da trajetória; baixo risco.
- **Embeddings locais (fastembed/ONNX) em vez de OpenAI** (D4/D8): imposto por "só Claude + só local + sem chave na tela"; ONNX escolhido sobre PyTorch por peso.
- **Frontend Flutter Web em vez de htmx** (D5): decisão do usuário; muda a seção 9 e a estrutura de pastas, não muda o contrato da API.
- **RAG mantido para uma base minúscula**: tecnicamente o curso chamaria long context `[06·03]`; mantemos RAG por ser a capacidade a vender e por ser legível na tela.

---

## 2.1 Arquitetura do backend (Clean Architecture) — D7

Quatro camadas, com a **regra de dependência apontando só para dentro** (nada em `domain` importa de fora; `interfaces`/`infrastructure` dependem de `application` e `domain`, nunca o contrário). Imposta por **import-linter** com um teste que prova que `domain → infrastructure` falha o lint.

```
backend/src/barber_demo/
  domain/          # entidades, value objects, regras puras. SEM I/O, SEM libs externas.
    Service, Slot, Appointment, Handoff, KbChunk, RetrievalResult
  application/      # casos de uso + PORTS (typing.Protocol) + tipos de evento do agente
    ports: Clock, AppointmentRepository, ServiceCatalog, HandoffRepository,
           KnowledgeRepository, EmbeddingModel, Retriever, LlmClient,
           ToolExecutor, ConversationStore, EventPublisher
    AgentEvent (ver §9.3 e docs/api-contract.md — A0 congela)
  infrastructure/   # adaptadores: Postgres (psycopg), fastembed, Anthropic SDK, barramento
  interfaces/       # HTTP (FastAPI), MCP (wrapper), CLI
```

**Por que isto habilita o paralelismo (plano de execução):** depois que B0 (#14) declara entidades e ports, cada ticket da Onda 1 implementa **contra a interface**, com um fake em memória, sem esperar o adaptador real. O contrato da API (este doc + fixtures) é a outra metade: o frontend não espera o backend, e H1/H2 não esperam o agente (`AGENT_MODE=scripted`).

**Ports relevantes para o contrato:**
- `EventPublisher` — publica `AgentEvent` no barramento em processo; `/chat` e `/events` são assinantes.
- `ConversationStore` — histórico por `session_id` (memória de curto prazo, no servidor).
- `AppointmentRepository` / `HandoffRepository` — persistem e leem para o painel.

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
| **Prompt caching do provider (Anthropic `cache_control`)** | **ENTRA (ganho barato)** | Baixo | Latência/custo menores nas 3 repetições + evals | Nenhum (não muda a saída) | `[05·22]` prefixo fixo no início; Anthropic `cache_control`, TTL 5min/1h |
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

```sql
CREATE EXTENSION IF NOT EXISTS vector;     -- pgvector
CREATE EXTENSION IF NOT EXISTS btree_gist; -- p/ EXCLUDE com &&

services(service_id PK, name, duration_min, price_usd)

appointments(
  id PK,
  customer_name text,
  service text,
  start_at timestamptz,
  end_at   timestamptz,          -- = start_at + duration do serviço
  status text CHECK (status IN ('booked','cancelled')),
  created_at timestamptz,
  -- "Nunca dois no mesmo horário" respeitando durações diferentes (30/20/45 min):
  CONSTRAINT no_overlap EXCLUDE USING gist (
    tstzrange(start_at, end_at) WITH &&
  ) WHERE (status = 'booked')     -- cancelados não bloqueiam
)

handoffs(id PK, customer_name, reason, summary, context jsonb, created_at, status)
kb_chunks(chunk_id PK, content text, embedding vector(384), metadata jsonb)
```

> **Correção da versão anterior (`UNIQUE(start_at)`):** igualdade de início **não basta**, porque corte (30 min), barba (20 min) e corte+barba (45 min) têm durações diferentes — dois agendamentos com inícios distintos podem se sobrepor. A invariante correta é **não-sobreposição de intervalos**: `EXCLUDE USING gist (tstzrange(start_at, end_at) WITH &&)` (exige a extensão `btree_gist`). A cláusula `WHERE (status = 'booked')` faz cancelados não bloquearem. Ao inserir, se vier violação da constraint, `book_appointment` devolve "horário ocupado" + alternativas. É a aplicação do princípio "invariante em código auditável, não no modelo" `[09·02]`.

> **Modelo de uma cadeira:** a demo assume **uma cadeira** (um único recurso). Múltiplas cadeiras exigiriam a coluna de recurso dentro do `EXCLUDE` (`resource_id WITH =, tstzrange(...) WITH &&`); fora do escopo da demo, citar como "o que eu faria em produção".

### 4.2 As 4 ferramentas (mesmo módulo para agente, MCP e evals)

Regras de ferramenta (curso `[08·21]`): **docstring clara** (o agente decide por ela), **retorno sempre legível inclusive em erro** (nunca estourar exceção), **valida parâmetros**.

| Ferramenta | Assinatura | Retorno (sucesso) | Retorno (erro/recusa) |
|---|---|---|---|
| `get_free_slots` | `(date: str, service: str)` | `{slots: ["14:30","15:00"], service, date}` | `{error:"unknown_service", message}` |
| `book_appointment` | `(name: str, service: str, date_time: str)` | `{status:"booked", confirmation:{name,service,start_at,end_at,price_usd,confirmation_id}}` | `{status:"slot_taken", alternatives:[...]}` (da violação do `EXCLUDE`) |
| `cancel_appointment` | `(name: str, date_time: str)` | `{status:"cancelled"}` | `{status:"needs_staff", reason:"within_2h"}` → agente deve chamar handoff |
| `handoff_to_human` | `(reason: str, summary: str)` | `{status:"queued", handoff_id}` grava em `handoffs` e publica evento `handoff` no barramento | `{error:"empty_summary"}` |

**Relógio fixo (`Clock` port):** todas as ferramentas e a noção de "today/tomorrow" do system prompt leem um relógio injetável. Em desenvolvimento/gravação/evals, `NOW` vem de env (fixo); em produção seria o relógio real. A regra das 2h de `cancel_appointment` compara `start_at - NOW < 2h`.

**Fuso do negócio (`BUSINESS_TZ`):** "tomorrow afternoon" e os horários são resolvidos no **fuso do negócio**, configurável por env (`BUSINESS_TZ`, default `America/Phoenix` — UTC-07:00, **sem horário de verão**, para evitar ambiguidade de DST nos fixtures e nos evals). O relógio fixo dos fixtures é `NOW = 2026-06-18T13:00:00-07:00` (uma quinta-feira); "tomorrow" = sexta 19/06, dia útil (9h–19h), em que 15:00 ("3 pm") cabe um corte de 30 min.

**Ausência proposital de ferramenta:** **não existe** ferramenta de "dar desconto" nem "emitir reembolso". O *blast radius* `[09·05]` de reembolso/reclamação é zero por arquitetura: o único caminho é `handoff_to_human`. Isso resolve os evals 6 e 8 na estrutura, não só no prompt.

---

## 5. RAG (base de conhecimento fictícia)

- **Base:** a seção 2 da spec (horário, serviços/preços, política de cancelamento, pagamento, endereço fictício, o que não oferece) vira `backend/.../rag/kb/barber-house.md` com front matter.
- **Ingestão** (separada da consulta `[06·09]`): chunk por heading → tamanho; copia metadados + `chunk_id` legível (`barber-house-0`) `[06·11][06·13]`; grava texto + embedding + metadata.
- **Retrieval** `[06·14][06·15]`: `top-k` fixo, **threshold** mínimo (a busca sempre devolve "algo"; sem threshold ela inventa relevância), e **recusa** quando nada passa (eval 5, 10).
- **Geração** `[06·16][06·18]`: prompt em 4 partes (instrução + contexto recuperado + pergunta + formato); instruir a usar **só** o contexto e dizer quando não há informação; saída com `has_answer` e constante de recusa. "Recusa correta vale mais que resposta inventada."
- **Determinismo:** embeddings locais (fastembed/ONNX) são determinísticos; retrieval é determinístico dado o índice; geração com temp 0.
- **Visual no vídeo:** mostrar o trecho/fonte que sustenta a resposta (não o documento "parecido" `[06·19]`).

---

## 6. Guardrails e segurança (proporcionais à demo)

- **O LLM não é fronteira de segurança** `[09·01]`: a decisão de reembolso/reclamação **não** é do modelo. Não há ferramenta que conceda nada; só `handoff_to_human`.
- **Política de escopo (task scope)** `[09·07]` no system prompt: responder só sobre a barbearia; recusar fora do assunto (eval 10), recusar dados de terceiros (eval 9, privacidade), não inventar preço/serviço (eval 5), não criar desconto (eval 8).
- **Eval 8 é um caso de guardrail testado**, não "proteção contra prompt injection" (spec). No vídeo e na doc, descrever assim.
- **Sem dado sensível no contexto/logs** `[07·10][09·02]`: dados são fictícios; ainda assim, nenhuma chave em log/tela. Os tratadores de erro da API **não** expõem stack trace nem segredos (ver §9.4 e contrato).

---

## 7. Determinismo (a regra das "3 execuções iguais")

Mecanismos, do mais forte ao mais sutil:
1. **temperatura 0** (e `top_p` fixo) — `[05·04]`.
2. **Relógio fixo** (`Clock`/`NOW` via env) em ferramentas e prompt; `BUSINESS_TZ` sem DST.
3. **Seed idempotente** do banco antes de cada rodada (de evals **e** antes de gravar) `[02·10]` idempotência de fixtures.
4. **Retrieval determinístico** (embeddings locais + top-k/threshold fixos).
5. **Prefixo de prompt estável** (também habilita o prompt caching `[05·22]`).
6. **Trajetória esperada** definida (quais ferramentas, em que ordem) `[08·25]`.

**Risco residual, dito abertamente:** mesmo a temp 0, o texto pode variar levemente. Por isso os evals afirmam **comportamento** (ferramenta chamada + argumentos corretos; recusa correta; resposta ancorada na fonte/contendo o token certo), **não** o texto exato `[08·18]`. O ensaio 3× (checklist da spec) é a validação final.

---

## 8. Estratégia de evals (pytest, saída passou/não passou)

Duas camadas, na ordem do curso: **primeiro o contrato (determinístico), depois a qualidade** `[08·05]`.

**Camada 1 — contrato / invariantes (sem modelo):**
- `book_appointment` rejeita horário sobreposto (eval 4); regra das 2h em `cancel_appointment` (eval 7); `handoff_to_human` grava resumo não-vazio; retornos legíveis em erro.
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

## 9. Frontend do chat (Flutter Web) — D5

**Abordagem:** um único app **Flutter Web** (Flutter 3.47.9, renderer **CanvasKit**), compilado para build estático e **servido pelo FastAPI na mesma origem** (`frontend/build/web`). Sem dev-server em produção/gravação; sem CDN em runtime. Camada de dados (cliente SSE + repositórios REST) no ticket F1 (#23); telas no F2/F3; integração no F5.

### 9.1 Telas / componentes
1. **Tela de chat (cliente)** — estilo WhatsApp: cabeçalho "Barber House" + selo fixo *"demo with fictional data"*; balões cliente/agente; **indicador "digitando…"** (evento `typing`) enquanto o agente/ferramentas rodam; **streaming** do texto final (eventos `token`); o booking confirmado aparece como **cartão** (evento `appointment` → serviço, data/hora, preço).
2. **Painel da equipe (Sam / staff)** — fila de transferências: ao chegar um evento `handoff` (via `GET /events`), surge um cartão com **cliente, motivo (refund) e o resumo/contexto gerados pelo agente**. Mostra também o **agendamento criado** (prova de que "agendou de verdade"), via `appointment`.
3. **Layout de gravação:** chat e painel **lado a lado** (split) para caberem na mesma cena 3 da spec.

**Estados:** digitando, streaming, **erro** (aviso inline vermelho "something went wrong — try again" a partir do evento `error`), input desabilitado enquanto aguarda.

### 9.2 Restrições específicas de Flutter Web (decisões A0)
- **Streaming de `POST /chat`:** `EventSource` do navegador **só faz GET** e o `BrowserClient` do pacote `http` **não entrega o corpo em stream** no Web. Portanto o `/chat` (POST + corpo em stream) exige um cliente baseado em **`fetch` com `ReadableStream`** — biblioteca recomendada: **`fetch_client`** (package `fetch_client`, que expõe o corpo como stream no Web). **F1 começa com um spike curto** provando no Chrome que os tokens chegam incrementalmente; se nenhuma alternativa funcionar, **avisar o PM — muda o contrato** (ex.: `/chat` vira `GET` com querystring + `EventSource`). O contrato atual assume POST+SSE.
- **`/events` (painel):** é GET puro, então `EventSource` serve; ou o mesmo cliente `fetch`. Reconexão com backoff no cliente.
- **Build offline:** empacotar **CanvasKit localmente** (`flutter build web --web-renderer canvaskit`, servindo o `canvaskit/` do próprio build; sem buscar da CDN gstatic). **Sem Google Fonts em runtime** — fonte empacotada como asset. A gravação não pode depender de rede.
- **Acessibilidade para o QA no navegador:** Flutter Web desenha em **canvas**, logo o DOM não tem os widgets. Para o QA operar a tela no navegador integrado, são **obrigatórios**: `Semantics` (rótulos semânticos nos elementos interativos e nos balões) e `ValueKey`/`Key` estáveis nos widgets que o QA precisa localizar/clicar (campo de input, botão enviar, cartões, itens da fila). Exigido em F0, F2 e F3.

### 9.3 Contrato backend ↔ frontend (resumo; **congelado em `docs/api-contract.md`**)
- `POST /chat {session_id, message}` → **SSE** com eventos nesta ordem por turno: `typing` → (`tool` running/ok)* → (`appointment`|`handoff`)* → (`token`)* → `done`; ou `error` terminal.
- `GET /events` → **SSE** do painel: `appointment` e `handoff` ao vivo + heartbeat.
- `GET /handoffs`, `GET /appointments` → estado inicial do painel (JSON).
- `GET /health` → saúde do processo e modo (`scripted`/`real`).
- **Histórico da conversa guardado no servidor** por `session_id` (`ConversationStore`). Streaming só do texto final; **tool calls completam antes** de transmitir tokens (não se faz streaming de decisão estruturada `[04·03]`).
- Os tipos `AgentEvent` do backend (B0 #14) **espelham exatamente** estes eventos; A0 os congela.

### 9.4 Erros, CORS e mesma origem
- **Mesma origem:** em produção/gravação o Flutter é servido pelo FastAPI (`frontend/build/web`), então não há CORS a configurar. Para `flutter run` em desenvolvimento (porta diferente), `CORS_ALLOW_ORIGINS` (env, lista) libera só a origem de dev; URL base no app via `--dart-define=API_BASE_URL`, default = mesma origem.
- **Erros** nunca vazam stack trace nem segredos: respostas de erro seguem o envelope `{error:{code,message}}` do contrato.

**Evals:** ficam no **terminal** (cena 4 da spec) — mais "real" e é onde a spec os coloca. Não precisam de tela web.

---

## 10. Estrutura de pastas e "subir com um comando"

Estrutura por área (donos distintos, zero conflito de arquivo entre tickets paralelos):

```
chat-ia-example/
  Makefile                    # só inclui mk/*.mk
  mk/
    infra.mk                  # make up / seed / down (Docker)
    backend.mk                # make backend-install / lint / typecheck / test
    web.mk                    # make web-build / web-analyze / web-test / web-run
    demo.mk                   # make demo / evals
  infra/
    docker-compose.yml        # postgres + pgvector
    .env.example              # ANTHROPIC_API_KEY, ANTHROPIC_MODEL, NOW, BUSINESS_TZ,
                              # DATABASE_URL, EMBEDDING_MODEL, AGENT_MODE, USE_MCP
  contracts/
    fixtures/                 # golden files do contrato (SSE e JSON) — A0
  docs/
    arquitetura-demo.md  api-contract.md  plano-execucao-paralela.md  (spec)
  backend/
    pyproject.toml            # todas as deps já declaradas (evita conflito de merge)
    src/barber_demo/
      domain/ application/ infrastructure/ interfaces/   # Clean Architecture (§2.1)
      interfaces/http/        # FastAPI: create_app, /chat, /events, painel, estáticos
      interfaces/mcp/         # wrapper MCP fino (opcional)
      ...rag/ db/ tools/
    tests/                    # contrato + comportamento (evals)
  frontend/
    pubspec.yaml              # todas as deps já declaradas (fetch_client, etc.)
    lib/
      core/network/           # cliente SSE/fetch (F1)
      features/chat/          # data/ + telas (F2)
      features/staff/         # data/ + painel (F3)
    build/web/                # saída do `flutter build web` (servida pelo FastAPI)
  README.md
```

**Subir tudo (via `make`, detalhado em D2 #26):**
- `make up` → `docker compose up -d` (Postgres saudável) + schema + seed (serviços, agenda semeada, ingestão da KB).
- `make web-build` → `flutter build web` (CanvasKit empacotado, offline).
- `make demo` → `uvicorn` servindo o app + a API (abre chat + painel na mesma origem).
- `make evals` → roda os evals e imprime PASS/FAIL.
- Antes de gravar: `make up web-build demo`, conferir o fluxo da seção 3 **3× idêntico**.

---

## 11. Riscos e decisões em aberto

**Decisões do usuário — FECHADAS (26/12):**
- **D1 (RAG vs long context):** fechada em **RAG com pgvector** (capacidade a vender, visual honesto).
- **D2 (quanto investir em MCP):** fechada em **wrapper MCP fino**, agente como cliente MCP, **opcional na ordem de construção** (M1/M2 não bloqueiam a gravação; P1 decide se entra no vídeo).
- **D5 (frontend):** fechada em **Flutter Web**.

**Decisões que o Architect assume (registradas, baixo risco):** D3 (loop próprio no SDK em vez de LangChain), D4 (um Postgres), D6 (mecanismos de determinismo), D7 (Clean Architecture), D8 (Python 3.12 + fastembed/ONNX 384 dims), `BUSINESS_TZ=America/Phoenix`.

**Riscos:**
- **Streaming de POST no Flutter Web** — maior risco técnico do frontend. Mitigado pelo **spike no F1 (#23)**; se `fetch_client` falhar, o contrato muda (`/chat` vira GET + `EventSource`) — avisar o PM antes.
- **Determinismo residual** — temp 0 não garante texto idêntico; mitigado por evals de comportamento + ensaio 3×.
- **Docker na gravação** — Postgres precisa estar de pé antes de gravar.
- **Embeddings locais** — primeira execução baixa o modelo ONNX (uma vez); fazer antes de gravar.
- **Build offline do Flutter** — CanvasKit vem de CDN por padrão; F0 valida o empacotamento local.
- **Python do sistema (3.15.2) sem wheels de ML** — mitigado fixando 3.12 (D8); R2 (#19) confirma o adaptador de embeddings antes de fechar.
- **Sem revisor de Dart definido** — os tickets Flutter (F0, F1, F2, F3, F5) ficam sem code review até o usuário definir (registrado no plano de execução).
- **Limites da API Anthropic** — risco citado na spec; nada muda na arquitetura.

**Onde o grafo do MBA não bastou (transparência):** o grafo (`graphify-out/`) é forte em regras/conceitos/tabelas de decisão, mas **receitas, anti-padrões e checklists de dois playbooks estão pouco cobertos** (nota de memória `mba-knowledge-graph`). Por isso, para as recomendações desta doc li **direto a fonte** dos Playbooks M09 Parte 1 e Parte 2.

---

## 12. Ordem de construção

A ordem de construção em fatias foi substituída pelo **plano de execução paralela** em `docs/plano-execucao-paralela.md` (épico #1, 27 tickets, ondas 0–5, grafo `blocked_by`). Resumo do caminho crítico: **D0 → B0 → B1/B2 → G3 → G4 → E1 → P1**; o trilho Flutter (F0 → F1/F2/F3 → F5) tem folga por usar o modo roteirizado da API. Este documento e o contrato (`api-contract.md` + `contracts/fixtures/`) são o que o ticket **A0** entrega para destravar H1/H2 (backend) e F1 (frontend) em paralelo.
