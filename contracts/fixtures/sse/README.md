# Casos de borda do parser SSE

`framing_edgecases.sse` exercita o parser do frontend (F1 #23) além do caminho feliz:

- **Comentário/heartbeat:** linhas `: heartbeat` e `:keep-alive` — o parser as **ignora** (não geram evento).
- **`data:` em múltiplas linhas:** o evento `token` tem seu JSON quebrado em duas linhas `data:`. Por SSE, as linhas `data:` de um mesmo evento são unidas com `\n` **antes** de fazer o parse do JSON. O valor unido `{"text":\n "multi-line framing"}` é JSON válido → `{"text": "multi-line framing"}`.
- **CRLF:** o arquivo usa terminadores `\r\n` (não `\n`). O parser deve tratar `\r\n` e `\n` igualmente.

A sequência canônica esperada está em `framing_edgecases.events.json` (os comentários não aparecem lá). O critério de aceite do F1 exige reproduzir essa sequência inclusive **cortando o stream em posições aleatórias** (frame partido no meio do chunk).
