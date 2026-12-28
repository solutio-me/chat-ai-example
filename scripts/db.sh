#!/usr/bin/env bash
# Banco por worktree + reset com confirmação. Dono: ticket D3 (#32).
#
# O Postgres do compose (contêiner e volume) é UM só, compartilhado por todos os
# checkouts. O que é por checkout é o BANCO dentro dele:
#   - checkout principal (o da gravação): o banco padrão do `.env` (barber_house), estável;
#   - worktree: <banco padrão>_<nome do diretório do worktree> (ex.: barber_house_feat_x),
#     com as extensões criadas. `reset` de um worktree nunca toca o banco de outro.
#
# Subcomandos (todos leem SÓ o arquivo .env, nunca DATABASE_URL do ambiente, para não
# derivar duas vezes quando o make já exportou a URL derivada):
#   name              nome do banco deste checkout
#   kind              default | worktree | custom
#   checkout          main | worktree (onde este script está rodando)
#   url VAR [SUFIXO]  valor de VAR (DATABASE_URL, EVAL_DATABASE_URL, TEST_DATABASE_URL)
#                     com o banco trocado pelo deste checkout (+SUFIXO); vazio se VAR
#                     não está no .env. No checkout principal devolve o valor original.
#   ensure            cria (idempotente) o banco deste checkout e os de EVAL/TEST, com extensões
#   reset [--force]   APAGA e recria o banco deste checkout, depois de mostrar qual e pedir
#                     para digitar o nome (ou FORCE=1 / --force em uso não interativo)
#   info              mostra o banco, o tipo e o servidor
#
# Variáveis: ENV_FILE, COMPOSE_FILE, DB_NAME (força o nome), DB_PER_WORKTREE=0 (usa o
# .env como está, sem derivar nome), FORCE=1. Nunca imprime senha nem URL completa.
# Bash 3.2 (macOS) compatível.

set -u
set -o pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 2

ENV_FILE="${ENV_FILE:-.env}"
COMPOSE_FILE="${COMPOSE_FILE:-infra/docker-compose.yml}"
PROJECT="barber-house-demo"

file_value() {  # valor de CHAVE no arquivo .env (nunca do ambiente), sem executá-lo
  [ -f "$ENV_FILE" ] || return 0
  sed -n "s/^[[:space:]]*\(export[[:space:]]\{1,\}\)\{0,1\}$1=//p" "$ENV_FILE" \
    | tail -1 | tr -d '\r' | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"
}

dbname_of_url() { printf '%s' "$1" | sed -n 's#^[A-Za-z+]*://[^/]*/\([^?]*\).*#\1#p'; }

sanitize() {  # minúsculas, só [a-z0-9_]
  printf '%s' "$1" | tr '[:upper:]' '[:lower:]' | sed -e 's/[^a-z0-9_]/_/g' -e 's/__*/_/g' \
    -e 's/^_//' -e 's/_$//'
}

is_main_checkout() {
  local gd cd_
  git rev-parse --git-dir >/dev/null 2>&1 || return 0
  gd="$(cd "$(git rev-parse --git-dir)" && pwd -P)"
  cd_="$(cd "$(git rev-parse --git-common-dir)" && pwd -P)"
  [ "$gd" = "$cd_" ]
}

base_name() {  # banco padrão: o do DATABASE_URL do .env, senão POSTGRES_DB, senão barber_house
  local url n
  url="$(file_value DATABASE_URL)"; n="$(dbname_of_url "$url")"
  [ -z "$n" ] && n="$(file_value POSTGRES_DB)"
  printf '%s' "${n:-barber_house}"
}

db_kind() {
  if [ -n "${DB_NAME:-}" ]; then echo custom
  elif [ "${DB_PER_WORKTREE:-1}" = 0 ] || is_main_checkout; then echo default
  else echo worktree; fi
}

db_name() {
  local base slug full hash
  base="$(base_name)"
  case "$(db_kind)" in
    custom) sanitize "$DB_NAME" ;;
    default) printf '%s' "$base" ;;
    worktree)
      slug="$(sanitize "$(basename "$(git rev-parse --show-toplevel)")")"
      full="${base}_${slug}"
      if [ "${#full}" -gt 54 ]; then   # limite do Postgres: 63; reserva espaço p/ _eval/_test
        hash="$(printf '%s' "$full" | cksum | awk '{printf "%08x", $1}')"
        full="$(printf '%s' "$full" | cut -c1-45)_${hash}"
      fi
      printf '%s' "$full" ;;
  esac
}

valid_name() { printf '%s' "$1" | grep -Eq '^[a-z0-9_]{1,63}$'; }

# Nome do banco já validado (^[a-z0-9_]{1,63}$), ou erro e saída 1 ANTES de qualquer SQL.
# Cobre o banco padrão, que vem cru do DATABASE_URL do .env (não passa pelo sanitize).
checked_name() {
  local n; n="$(db_name)"
  if ! valid_name "$n"; then
    echo "ERRO: nome de banco inválido (esperado [a-z0-9_], 1 a 63 caracteres). Corrija o DATABASE_URL/POSTGRES_DB no $ENV_FILE ou use DB_NAME=<nome>." >&2
    exit 1
  fi
  printf '%s' "$n"
}

db_url() {  # db_url VAR [SUFIXO]
  local var="$1" suffix="${2:-}" url nm
  url="$(file_value "$var")"
  [ -z "$url" ] && return 0
  if [ "$(db_kind)" = default ]; then printf '%s' "$url"; return 0; fi
  nm="$(checked_name)" || return 1
  printf '%s' "$url" | sed "s#^\\([A-Za-z+]*://[^/]*\\)/[^?]*#\\1/${nm}${suffix}#"
}

compose() { docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" "$@"; }

psql_db() {  # psql_db BANCO SQL  (usuário e senha vêm do ambiente do contêiner)
  compose exec -T db sh -c \
    'psql -U "$POSTGRES_USER" -d "$1" -v ON_ERROR_STOP=1 -qtA -c "$2"' _ "$1" "$2"
}

require_db() {
  command -v docker >/dev/null 2>&1 || { echo "ERRO: docker não encontrado no PATH."; exit 1; }
  [ -f "$ENV_FILE" ] || { echo "ERRO: $ENV_FILE não existe. Rode: cp .env.example .env"; exit 1; }
  [ -n "$(compose ps -q db 2>/dev/null)" ] || { echo "ERRO: o banco não está rodando. Rode: make up"; exit 1; }
}

create_one() {  # create_one NOME (idempotente, com extensões)
  local n="$1"
  valid_name "$n" || { echo "ERRO: nome de banco inválido (só a-z, 0-9, _; até 63)."; exit 1; }
  if [ "$(psql_db postgres "select 1 from pg_database where datname='$n'")" != 1 ]; then
    psql_db postgres "CREATE DATABASE \"$n\"" >/dev/null || exit 1
    echo "Banco criado: $n"
  fi
  psql_db "$n" "SET client_min_messages = warning; CREATE EXTENSION IF NOT EXISTS vector; CREATE EXTENSION IF NOT EXISTS btree_gist" \
    >/dev/null || exit 1
}

sibling_names() {  # bancos de EVAL/TEST deste checkout (só se definidos no .env)
  local v u
  for v in "EVAL_DATABASE_URL _eval" "TEST_DATABASE_URL _test"; do
    u="$(db_url "${v% *}" "${v#* }")"
    [ -n "$u" ] && { dbname_of_url "$u"; echo; }
  done
}

cmd_info() {
  local port; port="$(file_value POSTGRES_PORT)"
  echo "Banco em uso:   $(db_name)   (tipo: $(db_kind))"
  echo "Servidor:       compose '$PROJECT', contêiner 'db', 127.0.0.1:${port:-5432} (volume compartilhado)"
  [ "$(db_kind)" = default ] && echo "Aviso:          este é o banco PADRÃO (o da gravação)."
  return 0
}

cmd_reset() {
  local force="${FORCE:-0}" n answer
  [ "${1:-}" = "--force" ] && force=1
  n="$(checked_name)" || exit 1
  require_db
  echo "ATENÇÃO: isto APAGA o banco \"$n\" e todos os dados dele."
  cmd_info
  echo "O volume do Postgres NÃO é removido e os outros bancos do servidor não são tocados:"
  psql_db postgres "select datname from pg_database where datname not in ('postgres','template0','template1') order by 1" \
    | sed 's/^/                - /'
  if [ "$force" = 1 ]; then
    echo "FORCE=1: confirmação dispensada."
  elif [ -t 0 ]; then
    printf 'Para confirmar, digite o nome do banco (%s): ' "$n"
    read -r answer
    if [ "$answer" != "$n" ]; then echo "Nome diferente: nada foi apagado."; exit 1; fi
  else
    echo "Sem confirmação (stdin não é um terminal e FORCE não está definido): nada foi apagado."
    echo "Para uso não interativo: make reset-demo FORCE=1"
    exit 1
  fi
  psql_db postgres "DROP DATABASE IF EXISTS \"$n\" WITH (FORCE)" >/dev/null || exit 1
  create_one "$n"
  echo "Banco \"$n\" apagado e recriado vazio."
}

cmd_ensure() {
  local n
  n="$(checked_name)" || exit 1
  require_db
  create_one "$n"
  for n in $(sibling_names); do create_one "$n"; done
}

case "${1:-}" in
  name)   checked_name; echo ;;
  kind)   db_kind ;;
  checkout) if is_main_checkout; then echo main; else echo worktree; fi ;;
  url)    db_url "${2:?uso: db.sh url VAR [SUFIXO]}" "${3:-}" ;;
  ensure) cmd_ensure ;;
  reset)  shift; cmd_reset "$@" ;;
  info)   cmd_info ;;
  *) echo "uso: db.sh name|kind|url VAR [SUFIXO]|ensure|reset [--force]|info" >&2; exit 2 ;;
esac
