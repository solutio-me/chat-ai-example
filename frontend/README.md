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
    time/                   BusinessTime: instante <-> relógio de parede do negócio
    theme/                  paleta, espaçamento, ChatColors, tema
  features/
    chat/{domain,data,presentation}         ChatEvent (sealed), ChatRepository, ChatEventJson
    staff_panel/{domain,data,presentation}  StaffRepository
```

Regra de dependência: `app` → `features` → `core`. Os features não importam `app/`; o `ScriptedBackend` mora em `app/fake/` porque produz `ChatEvent` e alimenta as duas features.

- **F1** coloca os clientes HTTP/SSE em `features/*/data/` e troca o `case BackendMode.http` em `app/providers.dart`. O parser SSE entrega `(event, data)` ao `ChatEventJson.fromSse`, que já está testado contra os fixtures.
- Horários: os cartões guardam instantes; para exibir, `DemoFormat.time(businessTime.wall(card.startAt))` (provider `businessTimeProvider`).

## Contrato e fixtures

Os modelos seguem `docs/api-contract.md` (congelado). `test/contract/` lê `../contracts/fixtures` direto do disco:

- `scripted_backend_fixtures_test.dart`: cada mensagem de `chat/NN_*.request.json` passada ao `ScriptedBackend` emite **exatamente** os eventos de `NN_*.events.json` (mesmos pedaços de texto e cartões), e o painel termina igual a `panel/*.json`. Assim o modo roteirizado e a API real mostram a mesma conversa.
- `card_json_test.dart`: desserializa `panel/appointments.json`, `panel/handoffs.json` e os eventos do chat, e recusa payloads fora do contrato.
- **F2** e **F3** trocam os placeholders passados ao `AppShell` em `app/app.dart`.

## Automação no navegador (QA)

Flutter Web desenha em canvas; o DOM só expõe a árvore de semântica, que o `main.dart` liga no web. Cada controle principal tem um id em `core/automation/automation_ids.dart`, usado como `ValueKey` (testes) e como `Semantics.identifier`, que vira o atributo `flt-semantics-identifier`:

```js
document.querySelector('[flt-semantics-identifier="demo-badge"]')  // selo
document.querySelector('[flt-semantics-identifier="chat-area"]')   // área do chat
document.querySelector('[flt-semantics-identifier="staff-panel"]') // painel
```

## Sem rede em runtime

- Fonte **Inter** empacotada em `assets/fonts/inter` (licença OFL em `OFL.txt`), usada como fonte padrão do tema: o Flutter não busca fontes no CDN.
- Ícones Material empacotados pelo próprio build.
- CanvasKit local via `--no-web-resources-cdn` no `make web-build`.
- `web/flutter_bootstrap.js` aponta o fallback de fontes (`fontFallbackBaseUrl`) para `assets/fallback-fonts/`, que **não existe de propósito**: nada sai para o `fonts.gstatic.com`. Consequência: use só glifos do Inter e dos Material Icons nos textos da interface (sem emoji, sem CJK); um glifo fora disso vira quadradinho e gera um 404 local.
