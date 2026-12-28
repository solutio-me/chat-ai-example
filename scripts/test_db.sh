#!/usr/bin/env bash
# Testes do scripts/db.sh SEM Docker (docker falso que só registra as chamadas).
# Cobre o bloqueante da revisão do #32: nome inválido nunca chega ao SQL. `make db-test`.
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/bin"
cat > "$TMP/bin/docker" <<'FAKE'
#!/usr/bin/env bash
echo "$*" >> "$DOCKER_LOG"
case "$*" in
  *"ps -q db"*) echo fakecid ;;
  *"select 1 from pg_database"*) echo 1 ;;
esac
exit 0
FAKE
chmod +x "$TMP/bin/docker"
export PATH="$TMP/bin:$PATH" DOCKER_LOG="$TMP/docker.log" ENV_FILE="$TMP/env" FORCE=1
fails=0
check() { if [ "$2" = ok ]; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }
sql_calls() { grep -c "$1" "$DOCKER_LOG" 2>/dev/null || true; }

run_reset() {  # run_reset <DATABASE_URL>
  : > "$DOCKER_LOG"
  printf 'DATABASE_URL=%s\nPOSTGRES_USER=u\nPOSTGRES_PASSWORD=p\nPOSTGRES_DB=barber_house\n' "$1" > "$ENV_FILE"
  bash "$ROOT/scripts/db.sh" reset --force >"$TMP/out" 2>&1; echo $?
}

for bad in 'postgresql://u:p@h:5432/bar"ber' 'postgresql://u:p@h:5432/Barber' 'postgresql://u:p@h:5432/a-b' \
           "postgresql://u:p@h:5432/x';drop" 'postgresql://u:p@h:5432/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'; do
  rc="$(DB_PER_WORKTREE=0 run_reset "$bad")"
  if [ "$rc" != 0 ] && [ "$(sql_calls DROP)" = 0 ]; then r=ok; else r=no; fi
  check "nome inválido recusado sem DROP: $bad" "$r"
done

rc="$(DB_PER_WORKTREE=0 run_reset 'postgresql://u:p@h:5432/barber_house')"
if [ "$rc" = 0 ] && [ "$(sql_calls 'DROP DATABASE IF EXISTS "barber_house"')" = 1 ]; then r=ok; else r=no; fi
check "nome válido (padrão) apaga só o banco certo" "$r"

: > "$DOCKER_LOG"; unset FORCE
rc="$(printf 'DATABASE_URL=postgresql://u:p@h:5432/barber_house\n' > "$ENV_FILE"; DB_PER_WORKTREE=0 bash "$ROOT/scripts/db.sh" reset </dev/null >"$TMP/out" 2>&1; echo $?)"
if [ "$rc" != 0 ] && [ "$(sql_calls DROP)" = 0 ]; then r=ok; else r=no; fi
check "sem TTY e sem FORCE: nada apagado" "$r"

grep -q 'p@' "$TMP/out" && check "saída não vaza a URL/senha" no || check "saída não vaza a URL/senha" ok
[ "$fails" = 0 ] || { echo "$fails teste(s) falharam"; exit 1; }
echo "db.sh: todos os testes passaram"
