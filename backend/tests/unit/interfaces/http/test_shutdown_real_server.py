"""Prova do H2b (#35) contra um uvicorn **de verdade**, não o `TestClient`.

O QA do #35 achou que o `asyncio.Event` sinalizado em `app.py` nunca chega a tempo num
uvicorn real: o `Server.shutdown()` do uvicorn roda `_wait_tasks_to_complete()` (o log
"Waiting for connections to close") ANTES de `lifespan.shutdown()`, onde esse evento é
setado — com `/events` ou `/chat` ainda abertos, essa espera não termina sozinha e o
`asyncio.Event` nunca é visto pelos geradores. Confirmado lendo o fonte do uvicorn
instalado e reproduzindo o hang manualmente (sem o teto abaixo, o processo ficava vivo
por минutos). Os testes em `test_app.py`/`test_chat.py` usam `TestClient`, que simula o
lifespan sem essa espera — por isso passavam mesmo com o hang real presente, exatamente
o que o QA apontou. Este teste sobe o processo real e prova o que de fato corrige o
critério de aceite 1: o teto `--timeout-graceful-shutdown` (mesma flag de `mk/backend.mk`
e `mk/demo.mk`), que força o cancelamento da conexão pendurada passado esse prazo.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

_BACKEND_ROOT = Path(__file__).resolve().parents[3]
_TIMEOUT_GRACEFUL_SHUTDOWN = 1
_STARTUP_TIMEOUT_SECONDS = 15.0
_SHUTDOWN_SLACK_SECONDS = 6.0


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


def _wait_until_accepting_connections(port: int, proc: subprocess.Popen[str]) -> None:
    deadline = time.monotonic() + _STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            output = proc.stdout.read() if proc.stdout else ""
            raise AssertionError(f"uvicorn saiu cedo (código {proc.returncode}):\n{output}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.1)
    raise AssertionError("uvicorn não começou a aceitar conexões a tempo")


def test_real_uvicorn_sigterm_with_events_open_exits_within_graceful_timeout() -> None:
    port = _free_port()
    env = {**os.environ, "AGENT_MODE": "scripted"}
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "barber_demo.interfaces.http.main:app",
            "--port",
            str(port),
            "--timeout-graceful-shutdown",
            str(_TIMEOUT_GRACEFUL_SHUTDOWN),
        ],
        cwd=_BACKEND_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        _wait_until_accepting_connections(port, proc)
        with httpx.stream("GET", f"http://127.0.0.1:{port}/events", timeout=30.0) as response:
            assert response.status_code == 200
            # Dá um instante para o uvicorn registrar a conexão em `server_state` antes
            # do sinal — sem isso, um SIGTERM cedo demais pode "passar batido" (falso
            # negativo visto durante a investigação deste ticket: o processo some rápido
            # não porque o shutdown é gracioso, mas porque a conexão ainda nem tinha
            # sido contabilizada).
            time.sleep(0.3)
            start = time.monotonic()
            proc.send_signal(signal.SIGTERM)

            # CRÍTICO: o `with` do httpx só é fechado DEPOIS de `proc.wait()` abaixo.
            # Fechar o stream aqui (saindo do `with` logo após o sinal) derrubaria a
            # conexão do LADO DO CLIENTE e destravaria o servidor sozinho — mascarando
            # exatamente a regressão que este teste existe para pegar (foi assim que
            # uma primeira versão deste teste "passou" mesmo sem a flag
            # `--timeout-graceful-shutdown`, antes desta correção: o cliente fechava a
            # conexão ao sair do `with`, não o servidor que reagia ao sinal).
            try:
                proc.wait(timeout=_TIMEOUT_GRACEFUL_SHUTDOWN + _SHUTDOWN_SLACK_SECONDS)
            except subprocess.TimeoutExpired:
                # `proc.stdout` só devolve EOF quando o processo morre — lê-lo ANTES de
                # matar o processo travaria esta própria asserção (encontrado ao
                # verificar este teste): mata e espera primeiro, lê o log depois.
                proc.kill()
                proc.wait(timeout=5)
                output = proc.stdout.read() if proc.stdout else ""
                raise AssertionError(
                    "uvicorn não encerrou dentro do teto de --timeout-graceful-shutdown "
                    f"com /events aberto (regressão do H2b, #35):\n{output}"
                ) from None

        elapsed = time.monotonic() - start
        assert elapsed < _TIMEOUT_GRACEFUL_SHUTDOWN + _SHUTDOWN_SLACK_SECONDS
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
