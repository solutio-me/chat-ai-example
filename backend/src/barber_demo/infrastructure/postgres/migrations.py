"""Runner de migrations idempotente.

Aplica, em ordem pelo nome do arquivo, cada `.sql` de `backend/migrations/` que ainda
não está registrado na tabela de controle `schema_migrations`. Rodar de novo sem nada
pendente não faz nada (idempotente) — é o que sustenta `make migrate` e `make
reset-demo`.

Uso como script: `uv run python -m barber_demo.infrastructure.postgres.migrations`
(lê `DATABASE_URL` de `Settings.from_env()`).
"""

from __future__ import annotations

import logging
from pathlib import Path

import psycopg

from barber_demo.infrastructure.config import Settings, SettingsError
from barber_demo.infrastructure.logging import configure_logging

logger = logging.getLogger(__name__)

# backend/src/barber_demo/infrastructure/postgres/migrations.py -> backend/migrations
_MIGRATIONS_DIR = Path(__file__).resolve().parents[4] / "migrations"

_SCHEMA_MIGRATIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def pending_migrations(migrations_dir: Path = _MIGRATIONS_DIR) -> list[Path]:
    """Lista os arquivos `.sql` de `migrations_dir`, ordenados pelo nome do arquivo.

    Não olha a tabela de controle — é só a listagem em disco; `migrate()` decide o
    que, dentro dela, já foi aplicado.
    """
    return sorted(migrations_dir.glob("*.sql"))


def migrate(conn: psycopg.Connection, migrations_dir: Path = _MIGRATIONS_DIR) -> list[str]:
    """Aplica cada migration pendente de `migrations_dir`, em ordem.

    Cada migration roda na própria transação: se uma falhar, nenhuma mudança dela é
    gravada e as migrations já aplicadas antes permanecem intactas (a próxima chamada
    retoma dali, não refaz o que já passou). Devolve os nomes de arquivo aplicados
    *nesta* chamada (lista vazia se nada estava pendente).
    """
    with conn.cursor() as setup_cur:
        setup_cur.execute(_SCHEMA_MIGRATIONS_TABLE_SQL)
    conn.commit()

    applied: list[str] = []
    for path in pending_migrations(migrations_dir):
        version = path.name
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM schema_migrations WHERE version = %s", (version,))
            if cur.fetchone() is not None:
                continue
            cur.execute(path.read_text(encoding="utf-8"))
            cur.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
        conn.commit()
        applied.append(version)
        logger.info("migration aplicada", extra={"fields": {"version": version}})
    return applied


def main() -> None:
    configure_logging()
    try:
        settings = Settings.from_env()
    except SettingsError as exc:
        raise SystemExit(str(exc)) from exc
    if settings.database_url is None:
        raise SystemExit("DATABASE_URL não definida no ambiente (.env).")

    with psycopg.connect(settings.database_url) as conn:
        applied = migrate(conn)
    logger.info("migrate concluído", extra={"fields": {"applied": applied}})


if __name__ == "__main__":
    main()
