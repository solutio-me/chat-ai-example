# Versionamento e branch protection (CI2, #51)

## Como a versão sai

1. PRs entram na `main` por **squash**; o título do PR vira a mensagem do commit.
2. O workflow `Título do PR` barra título fora do padrão Conventional Commits
   (`feat:`, `fix:`, `docs:`...) e título terminado em `(#N)` escrito à mão (o
   GitHub acrescenta o número sozinho).
3. A cada push na `main`, o workflow `Release` (release-please) abre ou atualiza o
   PR `chore(main): release X.Y.Z` com o `CHANGELOG.md` e o bump:
   - `feat` → minor, `fix` → patch, `feat!`/`BREAKING CHANGE` → minor enquanto < 1.0;
   - `docs`, `chore`, `ci`, `test`... não geram versão sozinhos.
4. Mesclar esse PR cria a tag `vX.Y.Z` e o GitHub Release. Primeira versão: `0.1.0`.
   O manifesto começa em `0.0.0` (nada publicado ainda): o primeiro `feat` sobe o minor
   para `0.1.0`. Começar em `0.1.0` faria o primeiro PR propor `0.2.0`. Confira a versão
   proposta no primeiro PR de release antes de mesclar.

A última versão publicada fica em `.release-please-manifest.json` (e `version.txt`, criado pelo
release-please). `backend/pyproject.toml` e `frontend/pubspec.yaml` **não** são
alterados de propósito: mudar `pyproject.toml` desatualiza o `uv.lock` e reprova o
`uv sync --locked` do J1.

## Branch protection (sugestão: exige admin do repo, não é aplicada pelo pipeline)

A `main` já exige J1, J2 e J3, histórico linear e `enforce_admins`. Sugestão:
acrescentar o check do título do PR.

Required status checks (nomes exatos dos jobs):

- `J1 backend`
- `J2 integração (pgvector)`
- `J3 frontend`
- `Título do PR (conventional)`  ← novo

Em Settings → Branches → regra da `main`, ou, com admin:

```bash
gh api -X POST repos/solutio-me/chat-ai-example/branches/main/protection/required_status_checks/contexts \
  --input - <<< '["Título do PR (conventional)"]'
```

Reverter: `gh api -X DELETE .../required_status_checks/contexts --input - <<< '["Título do PR (conventional)"]'`.

Configuração de squash sugerida (Settings → General → Pull Requests): só "Allow squash
merging", título "Pull request title", mensagem "Pull request title". O GitHub ainda
anexa ` (#N)` ao título no squash; isso é do GitHub e o release-please aceita.

## PR de release e o CI

PRs criados com o `GITHUB_TOKEN` padrão não disparam outros workflows (regra do
GitHub). Duas saídas:

- **Recomendado:** secret de repositório `RELEASE_PLEASE_TOKEN`, um PAT fine-grained
  restrito a este repo (Contents e Pull requests: read/write; expira, renove). O CI e o
  check de título passam a rodar no PR de release.
- **Sem o secret:** o PR de release fica sem os checks obrigatórios. Feche e reabra o PR
  (ou dê push vazio na branch `release-please--branches--main`) para disparar o CI.

Requisito já atendido: Settings → Actions → "Allow GitHub Actions to create and approve
pull requests" está ligado.

## Rollback

Remover `release-please.yml` e `pr-title.yml` desliga tudo. Uma versão errada: apagar a
tag e o Release (`gh release delete vX.Y.Z --cleanup-tag`) e corrigir o manifesto.
