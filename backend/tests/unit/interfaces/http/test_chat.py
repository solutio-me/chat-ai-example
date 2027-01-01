"""Testes de `POST /chat` (H2): comparam o modo roteirizado com os fixtures golden de
`contracts/fixtures/chat/`, provam validação (422/413), que o painel recebe os cartões
ao vivo (`/events`) e que erro do agente ou desconexão do cliente nunca derrubam o
servidor.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from barber_demo.application.events import AgentEvent, DoneEvent, TypingEvent
from barber_demo.infrastructure.config import Settings
from barber_demo.infrastructure.events.in_process_bus import InProcessEventBus
from barber_demo.interfaces.http.app import create_app

_FIXTURES_DIR = Path(__file__).resolve().parents[5] / "contracts" / "fixtures"
_CHAT_FLOW = ("01_hours_and_price", "02_free_slots", "03_book", "04_refund_handoff", "06_thanks")


def _golden_settings() -> Settings:
    return Settings.from_env(
        {
            "NOW": "2026-06-18T13:00:00-07:00",
            "BUSINESS_TZ": "America/Phoenix",
            "AGENT_MODE": "scripted",
        }
    )


def _load_json(relative: str) -> Any:
    return json.loads((_FIXTURES_DIR / relative).read_text())


def _load_sse_text(relative: str) -> str:
    return (_FIXTURES_DIR / relative).read_text()


def _app(tmp_path: Path, *, event_bus: InProcessEventBus | None = None) -> Any:
    return create_app(
        settings=_golden_settings(),
        event_bus=event_bus,
        frontend_build_dir=tmp_path / "no-build-here",
    )


def _run_golden_flow(client: TestClient) -> list[str]:
    """Envia as 5 mensagens do fluxo golden na ordem e devolve o corpo SSE de cada uma."""
    bodies = []
    for name in _CHAT_FLOW:
        request = _load_json(f"chat/{name}.request.json")
        response = client.post("/chat", json=request)
        assert response.status_code == 200
        bodies.append(response.text)
    return bodies


def test_chat_scripted_flow_matches_golden_fixtures(tmp_path: Path) -> None:
    client = TestClient(_app(tmp_path))

    bodies = _run_golden_flow(client)

    for name, body in zip(_CHAT_FLOW, bodies, strict=True):
        assert body == _load_sse_text(f"chat/{name}.sse"), f"mismatch em {name}"


def test_chat_response_headers_match_contract(tmp_path: Path) -> None:
    client = TestClient(_app(tmp_path))

    response = client.post(
        "/chat", json={"session_id": "demo-session", "message": "Hi!"}
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/event-stream; charset=utf-8"
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["connection"] == "keep-alive"
    assert response.headers["x-accel-buffering"] == "no"


def test_chat_scripted_flow_is_deterministic_across_3_fresh_runs(tmp_path: Path) -> None:
    # Regra da spec (seção 3): o fluxo roteirizado precisa dar o MESMO resultado em 3
    # execuções seguidas antes de gravar — aqui, 3 apps/processos "frescos" distintos,
    # não 3 mensagens na mesma sessão já em andamento.
    runs = [
        _run_golden_flow(TestClient(_app(tmp_path / f"run-{i}")))
        for i in range(3)
    ]

    assert runs[0] == runs[1] == runs[2]


def test_chat_updates_the_panel_after_the_flow(tmp_path: Path) -> None:
    client = TestClient(_app(tmp_path))

    _run_golden_flow(client)

    assert client.get("/appointments").json() == _load_json("panel/appointments.json")
    assert client.get("/handoffs").json() == _load_json("panel/handoffs.json")


def test_chat_publishes_appointment_and_handoff_to_the_live_panel_bus(tmp_path: Path) -> None:
    bus = InProcessEventBus()
    client = TestClient(_app(tmp_path, event_bus=bus))
    received: list[dict[str, Any]] = []

    def _collect() -> None:
        with client.stream("GET", "/events") as response:
            for line in response.iter_lines():
                if line.startswith("event:"):
                    received.append({"event": line.removeprefix("event:").strip()})
                elif line.startswith("data:") and received:
                    received[-1]["data"] = json.loads(line.removeprefix("data:").strip())
                    if len(received) >= 2:
                        return

    thread = threading.Thread(target=_collect, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20.0
    while bus.subscriber_count() < 1 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert bus.subscriber_count() == 1

    _run_golden_flow(client)

    thread.join(timeout=20.0)
    assert not thread.is_alive()
    assert [item["event"] for item in received] == ["appointment", "handoff"]
    assert received[0]["data"]["card"]["confirmation_id"] == "apt_0001"
    assert received[1]["data"]["card"]["handoff_id"] == "ho_0001"


def test_chat_empty_message_returns_422_matching_golden_fixture(tmp_path: Path) -> None:
    client = TestClient(_app(tmp_path), raise_server_exceptions=False)

    response = client.post("/chat", json={"session_id": "demo-session", "message": "   "})

    assert response.status_code == 422
    assert response.json() == _load_json("errors/invalid_request.json")


def test_chat_message_too_long_returns_413_matching_golden_fixture(tmp_path: Path) -> None:
    client = TestClient(_app(tmp_path), raise_server_exceptions=False)

    response = client.post(
        "/chat", json={"session_id": "demo-session", "message": "x" * 2001}
    )

    assert response.status_code == 413
    assert response.json() == _load_json("errors/message_too_long.json")


def test_chat_returns_429_with_retry_after_once_the_per_minute_limit_is_exceeded(
    tmp_path: Path,
) -> None:
    settings = Settings.from_env(
        {
            "NOW": "2026-06-18T13:00:00-07:00",
            "BUSINESS_TZ": "America/Phoenix",
            "AGENT_MODE": "scripted",
            "RATE_LIMIT_PER_MINUTE": "2",
        }
    )
    client = TestClient(
        create_app(settings=settings, frontend_build_dir=tmp_path / "no-build-here"),
        raise_server_exceptions=False,
    )
    body = {"session_id": "demo-session", "message": "Hi"}

    assert client.post("/chat", json=body).status_code == 200
    assert client.post("/chat", json=body).status_code == 200

    response = client.post("/chat", json=body)

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "too_many_requests"
    assert int(response.headers["retry-after"]) >= 1


def test_chat_rate_limit_is_per_ip_not_per_session(tmp_path: Path) -> None:
    # Duas sessões diferentes vindas do MESMO cliente de teste (mesmo IP) consomem
    # o mesmo balde — o limite é por IP, não por `session_id`.
    settings = Settings.from_env(
        {
            "NOW": "2026-06-18T13:00:00-07:00",
            "BUSINESS_TZ": "America/Phoenix",
            "AGENT_MODE": "scripted",
            "RATE_LIMIT_PER_MINUTE": "1",
        }
    )
    client = TestClient(
        create_app(settings=settings, frontend_build_dir=tmp_path / "no-build-here"),
        raise_server_exceptions=False,
    )

    assert client.post(
        "/chat", json={"session_id": "session-a", "message": "Hi"}
    ).status_code == 200
    response = client.post("/chat", json={"session_id": "session-b", "message": "Hi"})

    assert response.status_code == 429


def test_chat_invalid_session_id_returns_422_envelope(tmp_path: Path) -> None:
    client = TestClient(_app(tmp_path), raise_server_exceptions=False)

    response = client.post("/chat", json={"session_id": "has spaces!", "message": "Hi"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


def test_chat_agent_error_becomes_terminal_error_event_and_server_stays_up(
    tmp_path: Path,
) -> None:
    class _BrokenAgent:
        def respond(self, session_id: str, message: str) -> Iterator[AgentEvent]:
            yield TypingEvent()
            raise RuntimeError("boom: should never reach the client")

    app = create_app(
        settings=_golden_settings(),
        agent_service=_BrokenAgent(),
        frontend_build_dir=tmp_path / "no-build-here",
    )
    client = TestClient(app, raise_server_exceptions=False)

    response = client.post("/chat", json={"session_id": "demo-session", "message": "Hi"})

    assert response.status_code == 200
    assert "boom" not in response.text
    assert "RuntimeError" not in response.text
    lines = [line for line in response.text.split("\n\n") if line]
    assert lines[0] == "event: typing\ndata: {}"
    assert lines[-1].startswith("event: error\n")
    error_data = json.loads(lines[-1].split("\n", 1)[1].removeprefix("data:").strip())
    assert error_data["code"] == "internal_error"

    # O servidor segue de pé e respondendo outras rotas normalmente.
    assert client.get("/health").status_code == 200


def test_chat_client_disconnect_mid_stream_does_not_crash_the_server(tmp_path: Path) -> None:
    client = TestClient(_app(tmp_path))

    with client.stream(
        "POST", "/chat", json={"session_id": "demo-session", "message": "Hi!"}
    ) as response:
        assert response.status_code == 200
        next(response.iter_lines())  # só lê o primeiro evento (`typing`) e sai do `with`
    # Sai do `with`: a conexão fecha como se o cliente (curl -N) tivesse caído no meio.

    # O servidor segue de pé e respondendo outras rotas normalmente.
    assert client.get("/health").status_code == 200
    assert client.post(
        "/chat", json={"session_id": "another-session", "message": "Hi!"}
    ).status_code == 200


def _drain_lines(response: Any, out: list[str]) -> None:
    for line in response.iter_lines():
        out.append(line)


def test_chat_in_progress_turn_does_not_block_server_shutdown(tmp_path: Path) -> None:
    """H2b (#35): um turno de `/chat` em andamento (a thread do agente ainda bloqueada,
    ex. chamada de rede no modo real) também não pode travar o shutdown do uvicorn — o
    stream precisa parar de repassar eventos assim que o PRÓPRIO servidor sinaliza
    desligamento, mesmo sem o agente ter terminado de responder. `client.portal` (anyio)
    sinaliza o `asyncio.Event` de forma thread-safe, sem fechar o transporte (que
    simularia desconexão do cliente, já coberto pelo teste acima, não shutdown)."""
    release = threading.Event()

    class _SlowAgent:
        def respond(self, session_id: str, message: str) -> Iterator[AgentEvent]:
            yield TypingEvent()
            release.wait(timeout=20.0)  # simula a chamada de rede real ainda em curso
            yield DoneEvent()

    app = create_app(
        settings=_golden_settings(),
        agent_service=_SlowAgent(),
        frontend_build_dir=tmp_path / "no-build-here",
    )

    try:
        with (
            TestClient(app) as client,
            client.stream(
                "POST", "/chat", json={"session_id": "demo-session", "message": "Hi!"}
            ) as response,
        ):
            assert response.status_code == 200
            out: list[str] = []
            reader = threading.Thread(target=_drain_lines, args=(response, out), daemon=True)
            reader.start()

            # Espera o `typing` para garantir que o turno começou e a thread do
            # agente está bloqueada em `release.wait()` — "em andamento" de verdade.
            deadline = time.monotonic() + 20.0
            while not out and time.monotonic() < deadline:
                time.sleep(0.01)
            assert out and out[0] == "event: typing"

            assert client.portal is not None
            client.portal.call(app.state.shutdown_event.set)

            reader.join(timeout=20.0)
            assert not reader.is_alive(), (
                "o stream /chat deveria terminar ao sinal de shutdown, mesmo com o "
                "turno ainda em andamento"
            )
    finally:
        release.set()  # libera a thread do agente, não vaza entre testes


def test_real_agent_mode_requires_a_composed_agent_service(tmp_path: Path) -> None:
    settings = Settings.from_env({"AGENT_MODE": "real"})

    with pytest.raises(ValueError, match="AGENT_MODE=real"):
        create_app(settings=settings, frontend_build_dir=tmp_path / "no-build-here")
