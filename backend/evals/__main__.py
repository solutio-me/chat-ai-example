"""CLI dos evals (E0 + E1):

    cd backend && uv run python -m evals pass   # demo com agente FALSO: só ✓, exit 0
    cd backend && uv run python -m evals fail   # demo com agente FALSO: um ✗, exit 1
    cd backend && uv run python -m evals live   # agente REAL (G4/G4b); `make evals`

`pass`/`fail` nunca tocam rede nem Postgres — provam só o FORMATO exato da saída e os
exit codes (critério de aceite de E0), com os agentes falsos de `evals/fakes.py`; a
prova automatizada do formato está em `backend/tests/evals/`.

`live` (ticket E1) é o que `make evals` chama: monta o agente real (mesma composição
de `make flow`, G4) e um `ScenarioReseeder` de Postgres (`evals/live.py`), e roda os 10
casos de `cases.yaml` contra ele. Falha de configuração (chave ausente, banco fora do
ar) sai com mensagem clara, nunca um stack trace — mesmo critério do G4b, #31.
"""

from __future__ import annotations

import logging
import os
import sys
import time

from evals.fakes import build_all_passing_facade, build_one_failing_facade
from evals.live import EVAL_DATABASE_URL_ENV_VAR, build_live_facade_and_reseeder, check_llm_credit
from evals.loader import load_cases
from evals.runner import run_and_report

_FAILING_CASE_ID_FOR_DEMO = "08_guardrail_discount"


def _run_live() -> int:
    from barber_demo.infrastructure.config import Settings, SettingsError
    from barber_demo.infrastructure.logging import configure_logging, resolve_log_level
    from barber_demo.interfaces.composition import CompositionError, build_composition

    # Pedido do usuário (ticket T1, #33): a tela de `make evals` tinha ~58 linhas de
    # log JSON por rodada, poluindo a gravação — por padrão só WARNING/ERROR aparecem
    # (ex.: o retry de texto vazio do G1, um upstream_error), nunca o INFO de cada
    # turno. `LOG_LEVEL=DEBUG make evals` continua disponível para depurar ao vivo.
    configure_logging(level=resolve_log_level(default=logging.WARNING))

    # Revisão do Revisor Python (E1, #27): nunca construir a composição contra
    # DATABASE_URL direto — `PostgresScenarioReseeder.reseed` (evals/live.py) roda
    # TRUNCATE a cada caso, e DATABASE_URL do .env do projeto é, por convenção, o
    # Postgres COMPARTILHADO entre agentes (usado por `make flow`/`make migrate`
    # etc.). EVAL_DATABASE_URL é uma variável separada, de uso único: sem ela,
    # falha aqui, nunca silenciosamente contra o banco compartilhado.
    eval_database_url = os.environ.get(EVAL_DATABASE_URL_ENV_VAR)
    if not eval_database_url:
        print(
            f"{EVAL_DATABASE_URL_ENV_VAR} não está definida. Os evals ao vivo rodam "
            "TRUNCATE em appointments/handoffs a cada caso — nunca aponte isto para o "
            "Postgres compartilhado do projeto. Defina "
            f"{EVAL_DATABASE_URL_ENV_VAR} com a URL de um banco isolado e descartável, "
            "exclusivo para rodar os evals, antes de 'make evals'.",
            file=sys.stderr,
        )
        return 1

    env = dict(os.environ)
    env["DATABASE_URL"] = eval_database_url
    try:
        settings = Settings.from_env(env)
    except SettingsError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    try:
        composition = build_composition(settings)
    except CompositionError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    try:
        # Pedido do usuário depois do saldo acabar no meio de uma bateria de evals
        # (E1, #27): 1 chamada mínima ANTES dos 10 casos, para nunca gastar as 10
        # (até o triplo, com os retries de texto vazio) só para redescobrir, caso a
        # caso, que a chave não tem saldo.
        credit_error = check_llm_credit(composition)
        if credit_error is not None:
            print(credit_error, file=sys.stderr)
            return 3

        cases = load_cases()
        facade, reseeder = build_live_facade_and_reseeder(composition)
        started_at = time.perf_counter()
        all_passed = run_and_report(cases, facade, reseeder)
        elapsed_seconds = time.perf_counter() - started_at
    finally:
        composition.close()

    # Duração à parte do relatório passou/não passou (stdout): a saída dele tem que
    # continuar só ✓/✗ + a linha final, sem nenhuma outra informação (critério de
    # aceite de E0) — isto não é uma contagem de casos, é quanto tempo a rodada levou,
    # pedido pelo E1 para caber na cena 4 do vídeo.
    print(f"evals levaram {elapsed_seconds:.1f}s", file=sys.stderr)
    return 0 if all_passed else 1


def main(argv: list[str]) -> int:
    scenario = argv[1] if len(argv) > 1 else "pass"
    if scenario not in {"pass", "fail", "live"}:
        print(f"uso: python -m evals [pass|fail|live] (recebido: {scenario!r})", file=sys.stderr)
        return 2

    if scenario == "live":
        return _run_live()

    cases = load_cases()
    facade = (
        build_all_passing_facade(cases)
        if scenario == "pass"
        else build_one_failing_facade(cases, _FAILING_CASE_ID_FOR_DEMO)
    )
    all_passed = run_and_report(cases, facade)
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
