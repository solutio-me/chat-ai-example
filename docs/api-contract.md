# Contrato da API — Barber House Demo (CONGELADO)

> **Status:** **CONGELADO** pelo ticket A0 (#13) em 26/12/2026. Backend (H1 #22, H2 #7) e frontend (F1 #23) implementam **contra este documento e os fixtures golden** de `contracts/fixtures/`, sem se bloquear.
> **Regra de mudança:** este contrato só muda por decisão registrada no épico #1, avisando backend **e** frontend. O único risco previsto que pode forçar mudança é o spike de streaming do F1 (ver §2.1); se cair, o `/chat` vira `GET` + `EventSource` e este doc é reemitido.
> **Arquitetura e racional:** `docs/arquitetura-demo.md`. **Dados 100% fictícios.**

---

## 0. Princípios

- **Mesma origem.** Em gravação/produção o app Flutter Web é servido pelo próprio FastAPI em `frontend/build/web`; não há CORS. Em desenvolvimento (`flutter run`, outra porta) o backend libera `CORS_ALLOW_ORIGINS` (env, lista separada por vírgula), **só** para dev.
- **JSON em UTF-8.** Corpos de request/response REST são `application/json; charset=utf-8`.
- **SSE para streams.** `/chat` e `/events` são `text/event-stream`.
- **Erros nunca vazam segredo nem stack trace.** Envelope único `{"error": {"code", "message"}}`.
- **Relógio fixo e fuso do negócio.** Timestamps de domínio (`start_at`, `end_at`, `created_at`) são **ISO 8601 com offset do `BUSINESS_TZ`** (default `America/Phoenix`, UTC-07:00, sem DST). O relógio `NOW` é injetável por env para determinismo.

---

## 1. `POST /chat` — conversa com streaming (SSE)

Envia uma mensagem do cliente e recebe a resposta do agente como um stream de eventos.

### 1.1 Request

- **Método/rota:** `POST /chat`
- **Content-Type:** `application/json`
- **Corpo:**

```json
{ "session_id": "demo-session", "message": "Hi! What time do you open on Saturday, and how much is a haircut?" }
```

### 1.2 Validação e limites

| Campo | Regra |
|---|---|
| `session_id` | string, obrigatório, `^[A-Za-z0-9_-]{1,64}$` |
| `message` | string, obrigatório, 1–2000 caracteres após `strip()`; não pode ser vazio/só espaços |

- Corpo inválido (schema/regex/vazio) → **HTTP 422**, corpo JSON `{"error":{"code":"invalid_request","message":...}}` (não é SSE).
- `message` acima de 2000 chars → **HTTP 413**, `{"error":{"code":"message_too_long","message":...}}`.
- Content-Type não-JSON ou JSON malformado → **HTTP 422** `invalid_request`.

### 1.3 Response (sucesso)

- **Status:** `200 OK`
- **Headers:** `Content-Type: text/event-stream; charset=utf-8`, `Cache-Control: no-cache`, `Connection: keep-alive`, `X-Accel-Buffering: no`.
- **Corpo:** stream SSE (framing em §4).

### 1.4 Eventos e ordem (por turno de 1 mensagem)

Ordem **garantida** dentro de um turno:

```
typing  →  (tool running → tool ok|error)*  →  (appointment | handoff)*  →  (token)*  →  done
```

ou, em falha a qualquer momento, um `error` **terminal** (nenhum `done` depois).

Regras de ordem (do racional em `arquitetura-demo.md` §9.3):
- `typing` é sempre o **primeiro** evento.
- **Tool calls completam antes** do texto: todos os `tool` e os cartões (`appointment`/`handoff`) vêm **antes** do primeiro `token`.
- Um turno sem ferramenta (ex.: resposta de RAG) é só `typing → token* → done`.
- `done` **ou** `error` encerra o stream (exatamente um dos dois, sempre o último).

### 1.5 Payload de cada evento

Cada evento SSE tem um nome em `event:` e um JSON em `data:`.

| `event:` | `data:` (JSON) | Significado |
|---|---|---|
| `typing` | `{}` | O agente começou a trabalhar (liga o indicador "digitando…"). |
| `tool` | `{"name": "<tool>", "status": "running"\|"ok"\|"error"}` | Progresso de uma ferramenta. `name` ∈ `get_free_slots`, `book_appointment`, `cancel_appointment`, `handoff_to_human`. |
| `token` | `{"text": "<pedaço>"}` | Pedaço do texto final. A concatenação de todos os `text`, na ordem, é a resposta completa. |
| `appointment` | `{"card": AppointmentCard}` | Agendamento confirmado (ver §3.1). |
| `handoff` | `{"card": HandoffCard}` | Transferência criada (ver §3.2). |
| `done` | `{}` | Fim normal do turno. |
| `error` | `{"code": "<code>", "message": "<texto legível>"}` | Fim por erro (ver §5). |

> O frontend liga `typing`→indicador, `token`→append incremental na bolha do agente, `appointment`/`handoff`→cartão, `done`→reabilita o input, `error`→aviso inline.

---

## 2. Notas de implementação para Flutter Web

### 2.1 Streaming de `POST /chat` (crítico)
`EventSource` do navegador **só faz GET**; o `BrowserClient` do pacote `http` **não entrega o corpo em stream** no Web. Para receber os `token` incrementalmente num **POST**, o cliente Flutter usa **`fetch` + `ReadableStream`** (recomendado: package **`fetch_client`**). O ticket F1 (#23) faz um **spike** provando no Chrome que os tokens chegam um a um; **se não houver alternativa viável, avisar o PM** — o contrato muda para `GET /chat?session_id=&message=` + `EventSource`, e este documento é reemitido. **Até lá, o contrato é POST+SSE.**

### 2.2 `/events` (painel)
É **GET** puro → `EventSource` nativo serve, ou o mesmo cliente `fetch`. O cliente reconecta com backoff; o parser SSE deve tolerar frame cortado no meio do chunk, `data:` em múltiplas linhas, linha de comentário (heartbeat) e `\r\n` (ver §4 e o fixture `sse/framing_edgecases.sse`).

---

## 3. Cartões (payloads estruturados)

### 3.1 `AppointmentCard`

```json
{
  "confirmation_id": "apt_0001",
  "customer_name": "Alex Demo",
  "service": "Haircut",
  "start_at": "2026-06-19T15:00:00-07:00",
  "end_at": "2026-06-19T15:30:00-07:00",
  "price_usd": 25,
  "status": "booked"
}
```

| Campo | Tipo | Nota |
|---|---|---|
| `confirmation_id` | string | `apt_` + sequência. |
| `customer_name` | string | |
| `service` | string | Nome legível: `Haircut`, `Beard trim`, `Haircut + beard`. |
| `start_at` / `end_at` | string ISO-8601 c/ offset | `end_at = start_at + duration_min`. |
| `price_usd` | number (inteiro) | USD. |
| `status` | `"booked"` \| `"cancelled"` | |

### 3.2 `HandoffCard`

```json
{
  "handoff_id": "ho_0001",
  "customer_name": "Alex Demo",
  "reason": "refund",
  "summary": "Customer Alex Demo requests a refund, citing a bad previous visit. Has a haircut booked for Fri Jun 19, 3:00 PM. Needs a staff decision on the refund.",
  "created_at": "2026-06-18T13:00:05-07:00",
  "status": "queued"
}
```

| Campo | Tipo | Nota |
|---|---|---|
| `handoff_id` | string | `ho_` + sequência. |
| `customer_name` | string | Pode ser `null` se o cliente não se identificou. |
| `reason` | string | Motivo curto: `refund`, `complaint`, `late_cancellation`, `out_of_scope`. |
| `summary` | string | Resumo gerado pelo agente (não-vazio; o backend recusa vazio). |
| `created_at` | string ISO-8601 c/ offset | |
| `status` | `"queued"` | |

---

## 4. Framing SSE (exato)

- Um evento = linhas `event:` e `data:`, terminado por **uma linha em branco**.
- `data:` pode aparecer em **várias linhas**; o valor é a junção das linhas de `data:` com `\n`. Nos fixtures o JSON cabe numa linha; o parser **deve** aceitar multi-linha mesmo assim.
- **Heartbeat / comentário:** linha começando com `:` (ex.: `: heartbeat`). O cliente ignora. Enviado a cada **15 s** de silêncio para manter a conexão viva (importante no `/events`).
- Fim de linha: os fixtures usam `\n` (LF). O parser **deve** aceitar `\r\n` também (fixture de edge case usa CRLF).
- Charset UTF-8.

Exemplo de dois eventos:

```
event: typing
data: {}

event: token
data: {"text": "On Saturdays"}

```

---

## 5. Códigos de erro

Envelope único em todos os casos: `{"error": {"code": "<code>", "message": "<texto legível, sem segredo>"}}`.

| `code` | Onde | HTTP (se REST) | Significado |
|---|---|---|---|
| `invalid_request` | `/chat`, REST | 422 | Corpo/validação inválidos. |
| `message_too_long` | `/chat` | 413 | `message` > 2000 chars. |
| `rate_limited` | `/chat` (evento `error`) ou REST | 429 | Limite da API Anthropic atingido. |
| `upstream_error` | `/chat` (evento `error`) | — | Falha ao falar com o Claude (após o `200`/stream já aberto). |
| `internal_error` | qualquer | 500 | Erro inesperado; **sem** stack trace na resposta. |
| `not_found` | REST | 404 | Rota/recurso inexistente. |

**Regra do stream:** depois que o `200 OK` do `/chat` saiu e o stream abriu, falhas **não** mudam o status HTTP — viram um evento `error` terminal no stream. Erros de validação (§1.2) acontecem **antes** do stream e usam o status HTTP.

---

## 6. `GET /appointments` — estado do painel (agendamentos)

- **200 OK**, `application/json`.
- Ordenado por `start_at` crescente.

```json
{ "appointments": [ /* AppointmentCard, ... */ ] }
```

## 7. `GET /handoffs` — estado do painel (transferências)

- **200 OK**, `application/json`.
- Ordenado por `created_at` **decrescente** (mais recente primeiro).

```json
{ "handoffs": [ /* HandoffCard, ... */ ] }
```

## 8. `GET /events` — atualizações ao vivo do painel (SSE)

- **200 OK**, `text/event-stream` (mesmos headers do §1.3).
- Emite `appointment` e `handoff` (mesmos payloads do §3) **quando** um booking/handoff é criado, mais heartbeat (`: heartbeat`) a cada 15 s.
- **Barramento em processo** (`EventPublisher`): vários assinantes recebem o mesmo evento; um assinante lento/que caiu **não** trava os outros nem derruba o servidor.
- Não reenvia o histórico ao conectar (o cliente carrega o estado inicial por `/appointments` e `/handoffs`, depois escuta `/events`).
- Reconexão é responsabilidade do cliente (backoff).

## 9. `GET /health` — saúde e modo

- **200 OK**, `application/json`.

```json
{ "status": "ok", "mode": "scripted", "db": "ok", "time": "2026-06-18T13:00:00-07:00" }
```

| Campo | Valores |
|---|---|
| `status` | `"ok"` \| `"degraded"` |
| `mode` | `"scripted"` \| `"real"` (de `AGENT_MODE`) |
| `db` | `"ok"` \| `"down"` |
| `time` | ISO-8601 (relógio efetivo, `NOW` se fixo) |

---

## 10. Variáveis de ambiente que afetam o contrato

| Env | Efeito no contrato |
|---|---|
| `AGENT_MODE` | `scripted` (respostas roteirizadas, sem LLM — destrava F5 sem o agente real) ou `real`. Aparece em `/health.mode`. **Os eventos/stream são idênticos nos dois modos.** |
| `BUSINESS_TZ` | Fuso dos timestamps de domínio (default `America/Phoenix`). |
| `NOW` | Relógio fixo opcional (gravação/evals). Reflete em `/health.time` e na noção de "tomorrow". |
| `CORS_ALLOW_ORIGINS` | Só dev: origens liberadas para `flutter run`. Vazio = mesma origem. |

---

## 11. Fixtures golden (`contracts/fixtures/`)

São a forma executável deste contrato. O backend compara suas respostas com eles; o frontend alimenta o parser com os `.sse` e confere a sequência `.events.json`. Fluxo da seção 3 da spec, com `NOW = 2026-06-18T13:00:00-07:00`, `BUSINESS_TZ=America/Phoenix`, `session_id=demo-session`. Ver `contracts/fixtures/README.md`.
