# Gate de evals ao vivo (`evals-live`)

Roda os 10 evals contra o agente **real** (API paga da Anthropic), **só antes de publicar a versão**. Nunca em PR nem em merge. Workflow: `.github/workflows/evals-live.yml`.

## Como usar (por release)

1. O release-please abre/atualiza o PR de release (`release-please--branches--main`).
2. **Actions → "Evals ao vivo" → Run workflow**, escolhendo a branch `release-please--branches--main`. O workflow só existe nessa branch depois que ela incorpora a `main` que o contém; se o GitHub responder 422 ("workflow not found"), atualize a branch do PR de release (ele se atualiza no próximo push na `main`) ou dispare em `main`.
3. Um revisor do environment aprova a execução (o job fica parado até lá).
4. Passou → pode mesclar o PR de release (a mesclagem cria a tag). Falhou → **não mescle**; corrija e rode de novo. Sem retry automático; no máximo 1 reexecução manual ("Re-run") por tentativa.

O check "Evals ao vivo" aparece no PR de release. O passo 4 é disciplina do revisor: não o marque como *required* na branch protection (bloquearia todos os PRs comuns, já que ele nunca roda neles).
O job de publicação do DK2 (#54) pode chamar este workflow com `uses: ./.github/workflows/evals-live.yml` e `needs:` para bloquear o build/push.

## Configuração feita pelo admin (uma vez, fora do repositório)

Só depois deste workflow estar revisado e na `main`. **A chave nunca vai por chat, PR, comentário ou log.**

1. Settings → Environments → **New environment** `evals-live`:
   - **Required reviewers**: você (e quem mais aprovar releases). Desmarque "Allow administrators to bypass" se quiser o gate também para admins.
   - **Deployment branches and tags**: *Selected* → `main`, `release-please--*` e a tag `v*`.
2. No environment:
   - **Secret** `ANTHROPIC_API_KEY`: chave **dedicada** a este gate, criada no Console da Anthropic **com teto de gasto mensal** (um workspace só para os evals). Secret do *environment*, nunca do repositório.
   - **Secret** `ANTHROPIC_MODEL`: o id do modelo. É secret de propósito: o repositório é público e uma *variable* apareceria em texto puro no cabeçalho do log.
3. Sem `RELEASE_PLEASE_TOKEN` nada muda aqui.

## Garantias

- Gatilho só `workflow_dispatch`/`workflow_call`; `concurrency: evals-live` (1 por vez, sem cancelar); nenhum retry; `timeout-minutes: 45`.
- `permissions: contents: read`; actions fixadas por SHA; `persist-credentials: false`.
- Banco `barber_house_eval` em Postgres efêmero (service container, sem senha), separado de produção; `EVAL_DATABASE_URL` nunca é o banco de produção.
- A chave só existe no passo dos evals (`env:` do passo), com `::add-mask::`; nenhum `set -x`/`env`/`printenv`.
- O `_run_live` já faz 1 chamada mínima antes dos casos e aborta se a chave estiver sem saldo.

## Rollback

Apague `.github/workflows/evals-live.yml` (ou reverta o commit) e, se quiser, o environment `evals-live` e seu secret. Nada mais depende disso até o DK2 referenciá-lo.

## O que observar

Custo por execução (≈10 conversas reais + 1 ping), tempo do download do modelo e-5-large no 1º run (depois vem do cache), e o gasto acumulado contra o teto da chave.
