# Frontend: simulador de chat da Barber House (Flutter Web)

> Demo with fictional data. Não é o agente de nenhum cliente.

## Versão

- **Flutter 3.47.9** (stable), **Dart 3.13.7**. O `pubspec.yaml` fixa `flutter: ">=3.47.9 <3.48.0"`.

## Comandos (da raiz do repositório)

| Alvo | O que faz |
|---|---|
| `make web-deps` | `flutter pub get` |
| `make web-run` | Roda no Chrome em `http://localhost:8085` (`WEB_DEVICE=web-server` para abrir em outro navegador) |
| `make web-build` | Build de release **offline** em `frontend/build/web` (`--no-web-resources-cdn`: CanvasKit empacotado) |
| `make web-serve` | Serve o build em `http://localhost:8086` |
| `make web-test` | Testes de unidade e de widget |
| `make web-analyze` | `dart format` (verificação) + `flutter analyze --fatal-infos` |
| `make web-api-fake` | API roteirizada local em `http://127.0.0.1:8787`, respondendo o contrato com os fixtures (para `BACKEND=http` sem o backend) |

Variáveis: `BACKEND=scripted|http` (padrão `scripted`, o backend fake em memória), `API_BASE_URL` (vazio = mesma origem). O relógio fixo do demo vem de `--dart-define=DEMO_NOW=2026-06-18T13:00:00-07:00` (padrão, o mesmo `NOW` dos fixtures; o offset é obrigatório). Fuso do negócio: America/Phoenix (UTC-07:00, sem horário de verão), em `core/time/business_time.dart`.

## Estrutura

```
lib/
  main.dart                 liga a semântica no web e sobe o ProviderScope
  app/                      raiz de composição: app, shell, selo, providers
    fake/                   ScriptedBackend (fluxo da seção 3) + repositórios fake
  core/                     sem dependência de feature
    automation/             ids estáveis (ValueKey + Semantics.identifier)
    config/                 AppConfig (--dart-define)
    contract/               CardJson: JSON dos cartões e do GET /appointments, /handoffs
    domain/                 AppointmentCard, HandoffCard (contrato §3)
    format/                 datas e dinheiro em inglês
    network/                ApiClient, parser SSE, erros tipados, backoff (F1)
    time/                   BusinessTime: instante <-> relógio de parede do negócio
    theme/                  paleta, espaçamento, ChatColors, tema
  features/
    chat/{domain,data,presentation}         ChatEvent (sealed), ChatRepository, HttpChatRepository
    staff_panel/{domain,data,presentation}  StaffRepository, HttpStaffRepository
tool/
  scripted_api_server.dart  API roteirizada local (make web-api-fake)
  network_probe/            página de diagnóstico da rede (só dev)
```

Regra de dependência: `app` → `features` → `core` (verificada por `test/architecture/layer_imports_test.dart`). Os features não importam `app/`; o `ScriptedBackend` mora em `app/fake/` porque produz `ChatEvent` e alimenta as duas features.

- Injeção de dependência: cada feature declara a sua porta (`features/chat/chat_providers.dart`: `chatRepositoryProvider`, `sessionIdProvider`; `features/staff_panel/staff_providers.dart`: `staffRepositoryProvider`), e `core/di/core_providers.dart` tem `appConfigProvider` e `businessTimeProvider`. As portas de repositório não têm implementação padrão: `app/providers.dart` as liga pela lista `appOverrides`, passada ao `ProviderScope` raiz em `main.dart` (nos testes, `...appOverrides` ou `chatRepositoryOverride` / `staffRepositoryOverride` isolados).
- Com `BACKEND=http`, `appOverrides` entrega `HttpChatRepository` e `HttpStaffRepository` (seção "Rede" abaixo); com `scripted`, os repositórios fake.
- Horários: os cartões guardam instantes; para exibir, `DemoFormat.time(businessTime.wall(card.startAt))` (provider `businessTimeProvider`).

## Contrato e fixtures

Os modelos seguem `docs/api-contract.md` (congelado). `test/contract/` lê `../contracts/fixtures` direto do disco:

- `scripted_backend_fixtures_test.dart`: cada mensagem de `chat/NN_*.request.json` passada ao `ScriptedBackend` emite **exatamente** os eventos de `NN_*.events.json` (mesmos pedaços de texto e cartões), e o painel termina igual a `panel/*.json`. Assim o modo roteirizado e a API real mostram a mesma conversa.
- `card_json_test.dart`: desserializa `panel/appointments.json`, `panel/handoffs.json` e os eventos do chat, e recusa payloads fora do contrato.
- **F2** e **F3** trocam os placeholders passados ao `AppShell` em `app/app.dart`.

## Rede (`BACKEND=http`, ticket F1)

- **Streaming do `POST /chat`**: o navegador só entrega o corpo aos poucos via `fetch` (o `BrowserClient` do `http` lê tudo de uma vez e o `EventSource` só faz GET). `core/network/http_client_factory.dart` usa o `FetchClient` do pacote `fetch_client` no web, em modo `cors` (o padrão do pacote é `no-cors`, que devolve resposta opaca) e sem cache; na VM (testes), o `http.Client` normal. O contrato POST+SSE fica como está.
- **Parser SSE** (`core/network/sse_decoder.dart`): incremental, aceita LF, CRLF e CR (inclusive CRLF partido entre dois pedaços), várias linhas `data:`, campo `event:`, comentários (`: heartbeat`), BOM e UTF-8 partido no meio de um caractere. Evento incompleto no fim do stream é descartado.
- **`ApiClient`**: base = mesma origem da página quando `API_BASE_URL` está vazio. Timeout de resposta de 15 s; dentro do stream, 45 s sem nenhum byte (o servidor manda heartbeat a cada 15 s) = conexão morta. Cancelamento aborta o `fetch` de verdade.
- **Erros**: tudo vira `ApiFailure` com `code` e uma mensagem em inglês que pode ir para a tela (a do servidor quando é curta e de uma linha; senão um texto fixo por status). Códigos do cliente: `network_error`, `timeout`, `connection_lost`, `invalid_response`, `cancelled`.
- **`HttpChatRepository`**: cada `send` emite os eventos do contrato e termina em `DoneEvent` ou `ErrorEvent` (falha de rede, HTTP 413/422/5xx, stream cortado antes do `done`, payload inválido). Uma mensagem nova na mesma sessão cancela a resposta anterior (que termina com `ErrorEvent(cancelled)`); cancelar a assinatura ou dar `dispose` (fechar a página) aborta a requisição. Eventos fora do contrato são ignorados.
- **`HttpStaffRepository`**: uma única conexão `/events` para todos os watchers, aberta com o primeiro e fechada com o último. Ordem de cada conexão: abre `/events`, carrega `/handoffs` e `/appointments`, aplica os eventos que chegaram no meio (o servidor não reenvia histórico) e junta cartões repetidos pelo id. Queda, fim do stream, HTTP de erro, silêncio ou evento malformado (também durante a carga das listas, que é abortada na hora): reconecta sozinho com backoff (0,5 s, dobrando até 10 s) e recarrega as listas; as listas antigas ficam na tela enquanto isso. `watchStatus()` diz `connecting`, `live` ou `reconnecting`.

Para ver no navegador sem o backend:

```sh
make web-api-fake                                              # API roteirizada em :8787
make web-run BACKEND=http API_BASE_URL=http://127.0.0.1:8787   # o app contra ela
curl -X POST http://127.0.0.1:8787/_dev/drop-events            # derruba o /events: o painel reconecta
curl -X POST http://127.0.0.1:8787/_dev/reset                  # volta agenda e handoffs ao estado inicial
```

A sonda `tool/network_probe/main.dart` (só dev, fora do app) mostra o tempo de chegada de cada evento do fluxo e o estado do `/events`: `flutter run -d web-server --web-port 8090 -t tool/network_probe/main.dart --dart-define=API_BASE_URL=http://127.0.0.1:8787`, botões `probe-run-chat` e `probe-drop-events`.

Testes: `test/core/network/` (parser contra todos os `.sse` dos fixtures, inteiros, byte a byte, cortados em cada posição e em cortes aleatórios) e `test/features/*/data/` (repositórios contra `test/support/fake_api_server.dart`, um servidor HTTP local que escreve o stream aos pedaços e consegue derrubar a conexão).

## Automação no navegador (QA)

Flutter Web desenha em canvas; o DOM só expõe a árvore de semântica, que o `main.dart` liga no web. Cada controle principal tem um id em `core/automation/automation_ids.dart`, usado como `ValueKey` (testes) e como `Semantics.identifier`, que vira o atributo `flt-semantics-identifier`:

```js
document.querySelector('[flt-semantics-identifier="demo-badge"]')  // selo
document.querySelector('[flt-semantics-identifier="chat-area"]')   // área do chat
document.querySelector('[flt-semantics-identifier="staff-panel"]') // painel
```

## Idioma da interface (i18n, ticket #45)

Os textos fixos do chat e do painel ficam em `core/l10n/app_strings.dart`, em inglês (padrão), pt-BR e espanhol, lidos com `AppStrings.of(context)`. São três tabelas escritas à mão, sem `intl` nem geração de código. O seletor "Idioma da interface" no cabeçalho (`language-picker`, opções `language-option-en|pt-BR|es`) troca os textos na hora, sem perder a conversa.

O idioma da interface é independente do idioma da conversa. As respostas do agente, o resumo do handoff e os nomes de serviço vêm do backend e não são traduzidos aqui. O selo "demo with fictional data" fica sempre em inglês.

Parâmetros de URL:

- `?ui=pt-BR` (ou `es`, `en`): abre já nesse idioma.
- `?picker=off`: esconde o seletor. Em inglês, o cabeçalho fica idêntico ao de antes do #45 (use na gravação em inglês se o quadro não puder mudar).

## Sem rede em runtime

- Fonte **Inter** empacotada em `assets/fonts/inter` (licença OFL em `OFL.txt`), usada como fonte padrão do tema: o Flutter não busca fontes no CDN.
- Ícones Material empacotados pelo próprio build.
- CanvasKit local via `--no-web-resources-cdn` no `make web-build`.
- `web/flutter_bootstrap.js` aponta o fallback de fontes (`fontFallbackBaseUrl`) para `assets/fallback-fonts/`, que **não existe de propósito**: nada sai para o `fonts.gstatic.com`. Consequência: use só glifos do Inter e dos Material Icons nos textos da interface (sem emoji, sem CJK); um glifo fora disso vira quadradinho e gera um 404 local.
