# Fixtures golden do contrato — Barber House Demo

Forma **executável** do contrato de `docs/api-contract.md`. Backend (H1 #22, H2 #7) e frontend (F1 #23) testam contra os **mesmos** arquivos, sem se bloquear.

## Condições fixas (determinismo)

- `NOW = 2026-06-18T13:00:00-07:00` (quinta-feira) · `BUSINESS_TZ = America/Phoenix` (UTC-07:00, sem DST)
- `session_id = demo-session`
- "tomorrow" = sexta **2026-06-19** (dia útil, 9h–19h)
- Agenda semeada com **14:00 ocupado** na sexta (para o eval 4 / horário ocupado); livres à tarde incluem 14:30 e 15:00.

## Estrutura

```
chat/     # fluxo da seção 3 da spec (POST /chat). Por mensagem:
  NN_nome.request.json     # corpo do POST /chat
  NN_nome.sse              # stream SSE exato (bytes LF), resposta esperada
  NN_nome.events.json      # sequência canônica de eventos parseados [{event,data}, ...]
panel/
  appointments.json        # GET /appointments após o fluxo
  handoffs.json            # GET /handoffs após o fluxo
  health.json              # GET /health (modo scripted)
  events.sse               # amostra de GET /events (heartbeat + appointment + handoff)
errors/
  invalid_request.json     # 422 — corpo inválido
  message_too_long.json    # 413 — message > 2000
  chat_upstream_error.sse  # falha do LLM após o stream abrir (evento error terminal)
sse/
  framing_edgecases.sse    # casos do parser: data multi-linha, heartbeat, CRLF
  framing_edgecases.events.json
```

## Como usar

- **Frontend (parser SSE, F1):** leia cada `*.sse` byte a byte (inclusive cortando o chunk em posições aleatórias) e confira que a sequência de eventos emitida é **idêntica** ao `*.events.json`. Para a concatenação do texto, junte os `data.text` dos eventos `token` na ordem.
- **Backend (H1/H2):** rode o fluxo em `AGENT_MODE=scripted` e compare o stream produzido com o `*.sse` (ou a sequência parseada com o `*.events.json`). Os endpoints do painel devem bater com `panel/*.json`.

## Convenções

- `*.events.json` é a verdade canônica da **sequência e payloads**. O `*.sse` é a mesma coisa serializada no framing do §4 do contrato (LF).
- Timestamps sempre ISO-8601 com offset `-07:00`.
- A ordem por turno é `typing → (tool)* → (appointment|handoff)* → (token)* → done` (ou `error` terminal).
