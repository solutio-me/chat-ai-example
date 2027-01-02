#!/usr/bin/env bash
# Check de pré-voo da gravação (`make doctor`). Dono: ticket D2 (#26).
#
# Só LÊ: não sobe contêiner, não escreve arquivo, não chama a API da Anthropic.
# Saída: uma linha `OK` ou `FAIL` (com a causa e o comando de correção) por checagem e
# um veredito final `OK` / `FAIL`. Código de saída: 0 se tudo OK, 1 se algo falhou.
#
# REGRA DE OURO: nunca imprimir um segredo. O script
#   - lê o .env com sed (nunca `source`/`export`), só as chaves que precisa;
#   - nunca ecoa o valor de ANTHROPIC_API_KEY (nem trecho, nem tamanho);
#   - usa `git grep -l` (só nomes de arquivo) na varredura de segredos, nunca o trecho;
#   - não usa `set -x`.
# Bash 3.2 (macOS) compatível: sem arrays associativos.

set -u
set -o pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 2

ENV_FILE="${ENV_FILE:-.env}"
COMPOSE_FILE="${COMPOSE_FILE:-infra/docker-compose.yml}"
DEMO_PORT="${DEMO_PORT:-8000}"
BUILD_DIR="${WEB_BUILD_DIR:-frontend/build/web}"
EMBED_CACHE="${EMBED_CACHE:-backend/.cache/fastembed}"

if [ -t 1 ]; then
  C_OK=$'\033[32m'; C_FAIL=$'\033[31m'; C_DIM=$'\033[2m'; C_OFF=$'\033[0m'
else
  C_OK=''; C_FAIL=''; C_DIM=''; C_OFF=''
fi

FAILS=0
WARNS=0
ok()   { printf '%sOK  %s %s%s\n' "$C_OK" "$C_OFF" "$1" "${2:+ ${C_DIM}— $2${C_OFF}}"; }
warn() { printf '%sAVISO%s %s\n       %s\n' "$C_DIM" "$C_OFF" "$1" "$2"; WARNS=$((WARNS + 1)); }
fail() { printf '%sFAIL%s %s\n       causa: %s\n' "$C_FAIL" "$C_OFF" "$1" "$2"; \
         [ -n "${3:-}" ] && printf '       corrija: %s\n' "$3"; FAILS=$((FAILS + 1)); }

# Valor de CHAVE no .env, sem executar o arquivo. Variável de ambiente já exportada
# vence o arquivo (mesma precedência do `uv run --env-file`). Aspas e CR são removidos.
env_value() {
  local key="$1" from_env
  from_env="$(printenv "$key" 2>/dev/null || true)"
  if [ -n "$from_env" ]; then printf '%s' "$from_env"; return; fi
  [ -f "$ENV_FILE" ] || return 0
  sed -n "s/^[[:space:]]*\(export[[:space:]]\{1,\}\)\{0,1\}${key}=//p" "$ENV_FILE" \
    | tail -1 | tr -d '\r' | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"
}

is_placeholder() {  # vazio ou valor de exemplo do .env.example
  case "$1" in
    ''|*REPLACE_ME*|*REPLACE_WITH*|*change-me*|*CHANGE_ME*|*your-key*|*xxxx*) return 0 ;;
  esac
  return 1
}

DB_SH="bash $ROOT/scripts/db.sh"
db_name="$(ENV_FILE="$ENV_FILE" $DB_SH name 2>/dev/null)"; db_name="${db_name:-barber_house}"
db_kind="$(ENV_FILE="$ENV_FILE" $DB_SH kind 2>/dev/null)"
db_checkout="$(ENV_FILE="$ENV_FILE" $DB_SH checkout 2>/dev/null)"

compose() { docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" "$@"; }

echo "Barber House Demo — check de pré-voo (nada abaixo imprime segredo)"
echo

# 1. Ferramentas -------------------------------------------------------------------
missing=''
for tool in uv docker flutter git; do
  command -v "$tool" >/dev/null 2>&1 || missing="$missing $tool"
done
if [ -z "$missing" ]; then ok "ferramentas (uv, docker, flutter, git)"
else fail "ferramentas" "não encontrado no PATH:$missing" "instale e rode: make setup"; fi

# 2. .env --------------------------------------------------------------------------
HAVE_ENV=1
if [ -f "$ENV_FILE" ]; then ok "$ENV_FILE existe"
else HAVE_ENV=0; fail "$ENV_FILE existe" "arquivo ausente" "cp .env.example .env  (e preencha)"; fi

# 3. Docker de pé ------------------------------------------------------------------
DOCKER_UP=0
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  DOCKER_UP=1; ok "Docker de pé"
else fail "Docker de pé" "o daemon não responde" "abra o Docker Desktop/OrbStack e rode: make up"; fi

# 4. Banco acessível e 5. KB ingerida (via `exec` no contêiner: credenciais ficam lá) ---
DB_UP=0
if [ "$DOCKER_UP" = 1 ] && [ "$HAVE_ENV" = 1 ]; then
  if [ -n "$(compose ps -q db 2>/dev/null)" ] \
     && compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$1" -tAc "select 1"' _ "$db_name" \
          >/dev/null 2>&1; then
    DB_UP=1; ok "banco acessível (Postgres + pgvector)" "banco $db_name ($db_kind)"
  else
    fail "banco acessível" "contêiner parado ou o banco '$db_name' não existe" "make up (cria o banco deste checkout)"
  fi
else
  fail "banco acessível" "depende de Docker e de $ENV_FILE (acima)" "make up"
fi

# 4b. Qual banco este checkout usa (D3): worktree nunca deve apontar para o padrão compartilhado
url_db="$(printf '%s' "$(env_value DATABASE_URL)" | sed -n 's#^[A-Za-z+]*://[^/]*/\([^?]*\).*#\1#p')"
if [ "$db_checkout" = worktree ] && [ "$db_kind" != worktree ]; then
  warn "banco deste worktree = '$db_name' (o banco PADRÃO compartilhado)" \
    "um reset aqui apagaria o banco da gravação. Remova DB_NAME/DB_PER_WORKTREE=0 para usar o banco do worktree."
elif [ -n "$url_db" ] && [ "$url_db" != "$db_name" ]; then
  warn "DATABASE_URL aponta para o banco '$url_db', não para '$db_name'" \
    "use os alvos make (eles exportam a URL do banco deste checkout) ou corrija o DATABASE_URL."
else
  ok "banco em uso: $db_name" "$db_kind, checkout $db_checkout"
fi

if [ "$DB_UP" = 1 ]; then
  chunks="$(compose exec -T db sh -c \
    'psql -U "$POSTGRES_USER" -d "$1" -tAc "select count(*) from kb_chunks"' _ "$db_name" 2>/dev/null \
    | tr -d '[:space:]')"
  case "$chunks" in
    ''|*[!0-9]*) fail "KB ingerida" "tabela kb_chunks ausente (migrations não aplicadas)" \
                      "make migrate ingest" ;;
    0)           fail "KB ingerida" "kb_chunks está vazia" "make ingest" ;;
    *)           ok "KB ingerida" "kb_chunks populada" ;;
  esac
else
  fail "KB ingerida" "sem banco para consultar" "make up migrate seed ingest"
fi

# 6. Modelo de embeddings em cache -------------------------------------------------
if [ -d "$EMBED_CACHE" ] && [ -n "$(find "$EMBED_CACHE" -name '*.onnx' -print -quit 2>/dev/null)" ]; then
  ok "modelo de embeddings em cache" "$EMBED_CACHE"
else
  fail "modelo de embeddings em cache" "nenhum .onnx em $EMBED_CACHE (a gravação rodaria offline)" \
       "make models"
fi

# 7. ANTHROPIC_API_KEY (presença, nunca o valor) e modelo -------------------------------
api_key="$(env_value ANTHROPIC_API_KEY)"
if is_placeholder "$api_key"; then
  fail "ANTHROPIC_API_KEY presente" "ausente ou ainda é o placeholder do .env.example" \
       "preencha ANTHROPIC_API_KEY no $ENV_FILE (nunca no código)"
else
  ok "ANTHROPIC_API_KEY presente" "valor não exibido"
fi
model_id="$(env_value ANTHROPIC_MODEL)"
if is_placeholder "$model_id"; then
  fail "ANTHROPIC_MODEL definido" "ausente ou ainda é o placeholder" \
       "preencha ANTHROPIC_MODEL no $ENV_FILE"
else
  ok "ANTHROPIC_MODEL definido" "valor não exibido (a versão do modelo não vai para a tela)"
fi

# 8. NOW (relógio fixo) ------------------------------------------------------------
now_value="$(env_value NOW)"
if [ -z "$now_value" ]; then
  fail "NOW definido" "sem relógio fixo, 'tomorrow afternoon' e a regra das 2h mudam a cada dia" \
       "defina NOW=2026-06-18T13:00:00-07:00 (ISO 8601 com fuso) no $ENV_FILE"
elif ! printf '%s' "$now_value" \
     | grep -Eq '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.]+(Z|[+-][0-9]{2}:?[0-9]{2})$'; then
  fail "NOW definido com fuso" "NOW não é ISO 8601 com fuso explícito (o backend recusa NOW sem fuso)" \
       "exemplo: NOW=2026-06-18T13:00:00-07:00"
else
  ok "NOW definido com fuso" "$now_value"
  # Fonte da verdade: contracts/fixtures/README.md (contrato congelado). Os slots do fluxo
  # da seção 3 e os evals dependem deste NOW exato; outro valor desloca os horários.
  contract_now="$(sed -n 's/^.*`NOW = \([^`]*\)`.*$/\1/p' contracts/fixtures/README.md 2>/dev/null | head -1)"
  contract_tz="$(sed -n 's/^.*`BUSINESS_TZ = \([A-Za-z_\/]*\)`.*$/\1/p' contracts/fixtures/README.md 2>/dev/null | head -1)"
  if [ -z "$contract_now" ]; then
    warn "NOW igual ao contrato" "não achei NOW em contracts/fixtures/README.md para comparar"
  elif [ "$now_value" != "$contract_now" ]; then
    fail "NOW igual ao contrato" "NOW difere do contrato congelado (contracts/fixtures/README.md); os horários do fluxo mudariam" \
         "defina NOW=$contract_now no $ENV_FILE"
  else
    ok "NOW igual ao contrato" "$contract_now"
  fi
  tz_value="$(env_value BUSINESS_TZ)"
  if [ -n "$contract_tz" ] && [ -z "$tz_value" ]; then
    warn "BUSINESS_TZ definido" "ausente no $ENV_FILE; o contrato usa $contract_tz (sem ele vale o padrão do backend)"
  elif [ -n "$contract_tz" ] && [ "$tz_value" != "$contract_tz" ]; then
    fail "BUSINESS_TZ igual ao contrato" "BUSINESS_TZ difere do contrato ($contract_tz)" \
         "defina BUSINESS_TZ=$contract_tz no $ENV_FILE (ou remova a linha)"
  fi
fi

# 7b. Sem tracing remoto do LangChain/LangSmith (ticket L4, #63) -------------------
# Nenhuma destas deve existir em nenhum ambiente do demo; `build_composition` também
# recusa a montagem se alguma estiver presente (mesma lista e mesmo critério de
# "valor ligado" de `_REMOTE_TRACING_ENV_VARS`/`_is_remote_tracing_value_active` em
# `backend/src/barber_demo/infrastructure/config.py` — confirmadas na fonte
# instalada de langsmith/langchain_core na revisão do #63). Só a PRESENÇA/um valor
# "ligado" é checado aqui, nunca o valor em si.
is_tracing_value_active() {  # vazio ou variação de "desligado" -> inativo
  case "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" in
    ''|0|false|no|off|none) return 1 ;;
    *) return 0 ;;
  esac
}
tracing_hits=''
for var in LANGCHAIN_TRACING_V2 LANGSMITH_TRACING_V2 LANGCHAIN_TRACING LANGSMITH_TRACING LANGCHAIN_HANDLER; do
  is_tracing_value_active "$(env_value "$var")" && tracing_hits="$tracing_hits $var"
done
[ -n "$(env_value LANGSMITH_API_KEY)" ] && tracing_hits="$tracing_hits LANGSMITH_API_KEY"
[ -n "$(env_value LANGCHAIN_API_KEY)" ] && tracing_hits="$tracing_hits LANGCHAIN_API_KEY"
if [ -z "$tracing_hits" ]; then
  ok "sem tracing remoto do LangChain/LangSmith" "nenhuma variável de tracing/API key ativa"
else
  fail "sem tracing remoto do LangChain/LangSmith" "presente(s):$tracing_hits" \
       "remova essas variáveis do $ENV_FILE (nunca permitidas neste demo)"
fi

# 8b. AGENT_MODE (a gravação usa o agente real) ------------------------------------
agent_mode="$(env_value AGENT_MODE)"; agent_mode="${agent_mode:-scripted}"
case "$agent_mode" in
  real) ok "AGENT_MODE=real" "agente real (a gravação usa este modo)" ;;
  scripted) warn "AGENT_MODE=scripted" \
      "fluxo roteirizado, sem modelo. Para gravar com o agente real, defina AGENT_MODE=real no $ENV_FILE." ;;
  *) fail "AGENT_MODE válido" "valor inesperado (esperado: scripted ou real)" \
       "defina AGENT_MODE=real ou scripted no $ENV_FILE" ;;
esac

# 8c. EVAL_DATABASE_URL: banco isolado dos evals ao vivo (make evals), nunca o do demo ---------
# Compara só host:porta/banco (sem credenciais) e nunca imprime nenhuma das URLs.
eval_url="$(env_value EVAL_DATABASE_URL)"
if [ -z "$eval_url" ]; then
  warn "EVAL_DATABASE_URL não definida" \
    "os evals ao vivo (make evals) truncam o banco: exigem um banco isolado e descartável, nunca o DATABASE_URL do demo"
else
  db_url="$(env_value DATABASE_URL)"
  if [ "${eval_url##*@}" = "${db_url##*@}" ]; then
    fail "EVAL_DATABASE_URL separada de DATABASE_URL" \
      "aponta para o MESMO banco do demo (os evals o truncariam)" \
      "use outro banco/porta para EVAL_DATABASE_URL no $ENV_FILE"
  else
    ok "EVAL_DATABASE_URL separada de DATABASE_URL" "valor não exibido"
  fi
fi

# 9. Build web ---------------------------------------------------------------------
if [ -f "$BUILD_DIR/index.html" ]; then ok "build web existe" "$BUILD_DIR"
else fail "build web existe" "$BUILD_DIR/index.html ausente" "make web-build"; fi

# 10. Portas livres ----------------------------------------------------------------
port_in_use() { nc -z 127.0.0.1 "$1" >/dev/null 2>&1; }
if port_in_use "$DEMO_PORT"; then
  fail "porta $DEMO_PORT livre (demo)" "já em uso por outro processo" \
       "libere-a (lsof -nP -iTCP:$DEMO_PORT -sTCP:LISTEN) ou use: make demo DEMO_PORT=<outra>"
else ok "porta $DEMO_PORT livre (demo)"; fi

pg_port="$(env_value POSTGRES_PORT)"; pg_port="${pg_port:-5432}"
if [ "$DB_UP" = 1 ]; then
  ok "porta $pg_port (Postgres)" "ocupada pelo nosso contêiner, como esperado"
elif port_in_use "$pg_port"; then
  fail "porta $pg_port livre (Postgres)" "ocupada por outro processo, não pelo nosso contêiner" \
       "libere-a ou mude POSTGRES_PORT e DATABASE_URL no $ENV_FILE"
else ok "porta $pg_port livre (Postgres)"; fi

# 11. Varredura de segredos nos arquivos versionados -------------------------------
# Só NOMES de arquivo são impressos, nunca o trecho que casou.
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  hits=''
  scan() {  # scan <rótulo> <regex ERE>
    # O trecho que casou passa pelo pipe mas nunca é impresso: só o nome do arquivo (cut).
    # Só linhas de arquivos de TESTE que se declaram fictícias (fake/dummy/placeholder)
    # são ignoradas; a chave REAL do .env é checada à parte, abaixo.
    local files
    files="$(git grep -nIE -e "$2" -- . ':!.env.example' ':!scripts/doctor.sh' 2>/dev/null \
      | grep -vE '^[^:]*(/tests?/|/test_[^:/]*|_test\.[a-z]+):[0-9]+:.*(fake|FAKE|dummy|DUMMY|placeholder)' | cut -d: -f1 | sort -u || true)"
    [ -n "$files" ] && hits="$hits
       $1: $(printf '%s' "$files" | tr '\n' ' ')"
  }
  scan "chave Anthropic"        'sk-ant-[A-Za-z0-9_-]{20,}'
  scan "chave AWS"              'AKIA[0-9A-Z]{16}'
  scan "token GitHub"           'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}'
  scan "token Slack"            'xox[baprs]-[A-Za-z0-9-]{10,}'
  scan "chave privada"          '-----BEGIN [A-Z ]*PRIVATE KEY-----'
  scan "atribuição de segredo"  "(api[_-]?key|secret|token|passw(or)?d)[A-Za-z_]*[[:space:]]*[:=][[:space:]]*[\"'][A-Za-z0-9/+_.=-]{20,}[\"']"
  # o valor REAL da chave do .env aparece em algum arquivo versionado?
  if ! is_placeholder "$api_key"; then
    if printf '%s\n' "$api_key" | git grep -qIF -f - -- . 2>/dev/null; then
      hits="$hits
       valor real de ANTHROPIC_API_KEY encontrado em arquivo versionado (veja: git grep -lF <chave>)"
    fi
  fi
  if git ls-files --error-unmatch "$ENV_FILE" >/dev/null 2>&1; then
    hits="$hits
       $ENV_FILE está versionado (deve estar no .gitignore)"
  fi
  if [ -z "$hits" ]; then ok "varredura de segredos nos arquivos versionados"
  else fail "varredura de segredos nos arquivos versionados" "possível segredo (só nomes de arquivo abaixo):$hits" \
            "remova do arquivo, rotacione a chave e reescreva o histórico se já foi commitada"; fi
else
  fail "varredura de segredos" "não é um repositório git" "rode dentro do clone"
fi

# 12. Nada que cite a versão do modelo na UI ----------------------------------------
# Regra do CLAUDE.md: não citar a versão do modelo Claude no vídeo nem nas propostas.
ui_paths=''
for p in frontend/lib frontend/web frontend/assets "$BUILD_DIR" backend/kb; do
  [ -e "$p" ] && ui_paths="$ui_paths $p"
done
# shellcheck disable=SC2086
model_hits="$(grep -rIlEi \
  -e 'claude[ _-]?(opus|sonnet|haiku|fable|[0-9])' \
  -e '\b(opus|sonnet|haiku|fable)[ _-]?[0-9]' \
  -e 'claude-[a-z]+-[0-9]' $ui_paths 2>/dev/null | head -10 | tr '\n' ' ')"
if [ -z "$model_hits" ]; then ok "UI sem versão do modelo Claude" "frontend, build web e KB"
else fail "UI sem versão do modelo Claude" "citação em: $model_hits" \
          "remova do texto visível (a versão do modelo não pode aparecer no vídeo)"; fi

# Veredito -------------------------------------------------------------------------
echo
if [ "$FAILS" -eq 0 ]; then
  printf '%sOK%s — pode gravar.' "$C_OK" "$C_OFF"
  [ "$WARNS" -gt 0 ] && printf ' (%s aviso(s) acima)' "$WARNS"
  echo
  exit 0
fi
printf '%sFAIL%s — %s checagem(ns) falharam; corrija e rode `make doctor` de novo.\n' \
  "$C_FAIL" "$C_OFF" "$FAILS"
exit 1
