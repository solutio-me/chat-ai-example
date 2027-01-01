"""Testes de `create_app` (H1): comparam com os fixtures golden de `contracts/fixtures/`,
provam que dois clientes em `/events` recebem o mesmo evento, que um cliente que cai não
derruba o servidor, que erro interno nunca vaza stack trace, e que a ausência do build do
Flutter faz a API avisar (não falhar).
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from barber_demo.application.events import AppointmentEvent, HandoffEvent, TypingEvent
from barber_demo.domain.appointment import Appointment
from barber_demo.domain.handoff import Handoff, HandoffReason
from barber_demo.domain.slot import Slot
from barber_demo.infrastructure.config import Settings
from barber_demo.infrastructure.events.in_process_bus import InProcessEventBus
from barber_demo.infrastructure.handoff_repository import InMemoryHandoffRepository
from barber_demo.infrastructure.scheduling.in_memory_appointment_repository import (
    InMemoryAppointmentRepository,
)
from barber_demo.interfaces.http.app import create_app

_FIXTURES_DIR = Path(__file__).resolve().parents[5] / "contracts" / "fixtures" / "panel"
_PHOENIX = ZoneInfo("America/Phoenix")


def _load_fixture(name: str) -> dict[str, Any]:
    return json.loads((_FIXTURES_DIR / name).read_text())  # type: ignore[no-any-return]


def _seeded_appointment_repo() -> InMemoryAppointmentRepository:
    appointment = Appointment(
        id="apt_0001",
        customer_name="Alex Demo",
        service_id="haircut",
        slot=Slot(
            start_at=datetime(2026, 6, 19, 15, 0, 0, tzinfo=_PHOENIX),
            end_at=datetime(2026, 6, 19, 15, 30, 0, tzinfo=_PHOENIX),
        ),
    )
    repo = InMemoryAppointmentRepository()
    repo.add(appointment)
    return repo


def _seeded_handoff_repo() -> InMemoryHandoffRepository:
    handoff = Handoff(
        id="ho_0001",
        session_id="demo-session",
        customer_name="Alex Demo",
        reason=HandoffReason.REFUND,
        reason_raw="refund",
        summary=(
            "Customer Alex Demo requests a refund, citing a bad previous visit. "
            "Has a haircut booked for Fri Jun 19, 3:00 PM. Needs a staff decision "
            "on the refund."
        ),
        context="",
        created_at=datetime(2026, 6, 18, 13, 0, 5, tzinfo=_PHOENIX),
    )
    repo = InMemoryHandoffRepository()
    repo.add(handoff)
    return repo


def _golden_settings() -> Settings:
    return Settings.from_env(
        {
            "NOW": "2026-06-18T13:00:00-07:00",
            "BUSINESS_TZ": "America/Phoenix",
            "AGENT_MODE": "scripted",
            "DATABASE_URL": "postgresql://demo:demo@localhost/barber_house",
        }
    )


def test_get_appointments_matches_golden_fixture(tmp_path: Path) -> None:
    app = create_app(
        settings=_golden_settings(),
        appointment_repo=_seeded_appointment_repo(),
        frontend_build_dir=tmp_path / "no-build-here",
    )
    client = TestClient(app)

    response = client.get("/appointments")

    assert response.status_code == 200
    assert response.json() == _load_fixture("appointments.json")


def test_get_handoffs_matches_golden_fixture(tmp_path: Path) -> None:
    app = create_app(
        settings=_golden_settings(),
        handoff_repo=_seeded_handoff_repo(),
        frontend_build_dir=tmp_path / "no-build-here",
    )
    client = TestClient(app)

    response = client.get("/handoffs")

    assert response.status_code == 200
    assert response.json() == _load_fixture("handoffs.json")


def test_get_health_matches_golden_fixture(tmp_path: Path) -> None:
    app = create_app(settings=_golden_settings(), frontend_build_dir=tmp_path / "no-build-here")
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == _load_fixture("health.json")


def test_get_health_reports_db_down_without_database_url(tmp_path: Path) -> None:
    settings = Settings.from_env({"NOW": "2026-06-18T13:00:00-07:00"})
    app = create_app(settings=settings, frontend_build_dir=tmp_path / "no-build-here")
    client = TestClient(app)

    assert client.get("/health").json()["db"] == "down"


def test_get_health_uses_db_ping_when_provided(tmp_path: Path) -> None:
    # Sem db_ping, "db" só reflete se DATABASE_URL está configurada (não se o Postgres
    # responde — revisão do #22, item 4). Com db_ping, a resposta vem dele de verdade,
    # mesmo contradizendo o que DATABASE_URL sozinha sugeriria.
    settings_with_url = Settings.from_env({"DATABASE_URL": "postgresql://demo@localhost/db"})
    app_ping_fails = create_app(
        settings=settings_with_url,
        db_ping=lambda: False,
        frontend_build_dir=tmp_path / "no-build-here",
    )
    assert TestClient(app_ping_fails).get("/health").json()["db"] == "down"

    settings_without_url = Settings.from_env({})
    app_ping_succeeds = create_app(
        settings=settings_without_url,
        db_ping=lambda: True,
        frontend_build_dir=tmp_path / "no-build-here",
    )
    assert TestClient(app_ping_succeeds).get("/health").json()["db"] == "ok"


def test_get_health_db_ping_does_not_block_other_requests(tmp_path: Path) -> None:
    # Revisão do #22, rodada 3: `get_health` é `async def`, mas chamava `db_ping()`
    # síncrono direto (ex.: `psycopg.connect` com timeout) — isso bloqueia o event
    # loop inteiro pela duração do ping, atrasando qualquer outra requisição
    # concorrente no mesmo loop (inclusive o SSE de /events). Simula um ping lento
    # com `time.sleep` e confere que /appointments, chamado em paralelo, não espera
    # por ele: a correção usa `asyncio.to_thread` para tirar o ping do loop.
    #
    # Precisa de `with TestClient(app) as client:` (não só `TestClient(app)`): sem o
    # `with`, o Starlette abre um portal/event loop NOVO e isolado para cada chamada
    # `.get()` (ver `_portal_factory` em `starlette.testclient`), então duas chamadas
    # em threads diferentes nunca disputam o mesmo loop e o teste passaria mesmo com
    # o bug. Dentro do `with`, todas as chamadas reusam o único portal/loop aberto
    # no `__enter__`, que é o cenário real de um servidor rodando.
    ping_delay = 0.3

    def _slow_ping() -> bool:
        time.sleep(ping_delay)
        return True

    app = create_app(db_ping=_slow_ping, frontend_build_dir=tmp_path / "no-build-here")

    with TestClient(app) as client:
        thread = threading.Thread(target=client.get, args=("/health",), daemon=True)
        start = time.monotonic()
        thread.start()
        time.sleep(ping_delay / 3)  # dá tempo do ping de /health começar antes do /appointments

        appointments_response = client.get("/appointments")
        appointments_elapsed = time.monotonic() - start

        thread.join(timeout=_SSE_READ_TIMEOUT)

    assert not thread.is_alive()
    assert appointments_response.status_code == 200
    assert appointments_elapsed < ping_delay, (
        "/appointments esperou o ping síncrono de /health: event loop bloqueado"
    )


def test_get_appointments_is_empty_by_default(tmp_path: Path) -> None:
    app = create_app(frontend_build_dir=tmp_path / "no-build-here")
    client = TestClient(app)

    assert client.get("/appointments").json() == {"appointments": []}


def test_404_returns_the_contract_error_envelope(tmp_path: Path) -> None:
    app = create_app(frontend_build_dir=tmp_path / "no-build-here")
    client = TestClient(app, raise_server_exceptions=False)

    response = client.get("/does-not-exist-as-a-file")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "A rota ou o recurso solicitado não existe.",
        }
    }


def test_internal_error_returns_json_envelope_without_stack_trace(tmp_path: Path) -> None:
    class _BrokenAppointmentRepository(InMemoryAppointmentRepository):
        def list_all(self) -> list[Appointment]:
            raise RuntimeError("boom: should never reach the client")

    app = create_app(
        appointment_repo=_BrokenAppointmentRepository(),
        frontend_build_dir=tmp_path / "no-build-here",
    )
    client = TestClient(app, raise_server_exceptions=False)

    response = client.get("/appointments")

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    assert "boom" not in json.dumps(body)
    assert "RuntimeError" not in json.dumps(body)
    assert "Traceback" not in response.text


def test_frontend_missing_warns_and_root_responds_without_crashing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    missing_dir = tmp_path / "frontend" / "build" / "web"

    with caplog.at_level("WARNING"):
        app = create_app(frontend_build_dir=missing_dir)

    assert any("Build do Flutter Web não encontrado" in record.message for record in caplog.records)

    client = TestClient(app)
    response = client.get("/")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "frontend_not_built"
    # A API continua respondendo normalmente — o problema é só o frontend.
    assert client.get("/health").status_code == 200


def test_frontend_present_serves_index_assets_and_spa_fallback(tmp_path: Path) -> None:
    build_dir = tmp_path / "web"
    build_dir.mkdir(parents=True)
    (build_dir / "index.html").write_text("<html>barber house</html>")
    assets_dir = build_dir / "assets"
    assets_dir.mkdir()
    (assets_dir / "logo.png").write_bytes(b"\x89PNG-fake-bytes")

    app = create_app(frontend_build_dir=build_dir)
    client = TestClient(app)

    root = client.get("/")
    assert root.status_code == 200
    assert "barber house" in root.text

    asset = client.get("/assets/logo.png")
    assert asset.status_code == 200
    assert asset.content == b"\x89PNG-fake-bytes"

    spa_route = client.get("/staff/queue")
    assert spa_route.status_code == 200
    assert "barber house" in spa_route.text

    # /health continua sendo a rota da API, não o fallback de SPA.
    assert client.get("/health").status_code == 200


def test_frontend_path_traversal_is_rejected(tmp_path: Path) -> None:
    build_dir = tmp_path / "web"
    build_dir.mkdir(parents=True)
    (build_dir / "index.html").write_text("<html>barber house</html>")
    secret = tmp_path / "secret.txt"
    secret.write_text("não deveria ser servido")

    app = create_app(frontend_build_dir=build_dir)
    client = TestClient(app, raise_server_exceptions=False)

    response = client.get("/../secret.txt")

    assert "não deveria ser servido" not in response.text


def test_cors_middleware_absent_by_default(tmp_path: Path) -> None:
    app = create_app(frontend_build_dir=tmp_path / "no-build-here")
    client = TestClient(app)

    response = client.get("/health", headers={"Origin": "http://localhost:5173"})

    assert "access-control-allow-origin" not in response.headers


def test_cors_middleware_allows_configured_dev_origin(tmp_path: Path) -> None:
    settings = Settings.from_env({"CORS_ALLOW_ORIGINS": "http://localhost:5173"})
    app = create_app(settings=settings, frontend_build_dir=tmp_path / "no-build-here")
    client = TestClient(app)

    response = client.get("/health", headers={"Origin": "http://localhost:5173"})

    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


# Testes de `/events` usam o `TestClient` síncrono (não `httpx.AsyncClient` +
# `ASGITransport`): o transporte genérico async do httpx drena a resposta inteira antes
# de devolvê-la, o que trava para sempre num SSE infinito como este. O `TestClient` do
# Starlette tem um transporte próprio que entrega o corpo incrementalmente — por isso os
# dois clientes concorrentes aqui são `threading.Thread`, não `asyncio.Task`.
_SSE_READ_TIMEOUT = 20.0


def _read_until_data_line(client: TestClient, out: list[str]) -> None:
    with client.stream("GET", "/events") as response:
        for line in response.iter_lines():
            if line.startswith("event:") or line.startswith("data:"):
                out.append(line)
            if line.startswith("data:"):
                return


def test_two_clients_on_events_receive_the_same_appointment_event(tmp_path: Path) -> None:
    bus = InProcessEventBus()
    app = create_app(event_bus=bus, frontend_build_dir=tmp_path / "no-build-here")
    client = TestClient(app)
    card = {
        "confirmation_id": "apt_0001",
        "customer_name": "Alex Demo",
        "service": "Haircut",
        "start_at": "2026-06-19T15:00:00-07:00",
        "end_at": "2026-06-19T15:30:00-07:00",
        "price_usd": 25,
        "status": "booked",
    }

    out_a: list[str] = []
    out_b: list[str] = []
    thread_a = threading.Thread(target=_read_until_data_line, args=(client, out_a), daemon=True)
    thread_b = threading.Thread(target=_read_until_data_line, args=(client, out_b), daemon=True)
    thread_a.start()
    thread_b.start()

    deadline = time.monotonic() + _SSE_READ_TIMEOUT
    while bus.subscriber_count() < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert bus.subscriber_count() == 2, "os dois clientes deveriam ter assinado o barramento"

    bus.publish("demo-session", AppointmentEvent(card=card))

    thread_a.join(timeout=_SSE_READ_TIMEOUT)
    thread_b.join(timeout=_SSE_READ_TIMEOUT)

    assert not thread_a.is_alive() and not thread_b.is_alive()
    data_a = next(line for line in out_a if line.startswith("data:"))
    data_b = next(line for line in out_b if line.startswith("data:"))
    assert data_a == data_b
    assert json.loads(data_a.removeprefix("data:").strip()) == {"card": card}


def test_events_only_forwards_appointment_and_handoff_events(tmp_path: Path) -> None:
    bus = InProcessEventBus()
    app = create_app(event_bus=bus, frontend_build_dir=tmp_path / "no-build-here")
    client = TestClient(app)
    handoff_card = {
        "handoff_id": "ho_0001",
        "customer_name": "Alex Demo",
        "reason": "refund",
        "summary": "needs a staff decision",
        "created_at": "2026-06-18T13:00:05-07:00",
        "status": "queued",
    }

    received: list[str] = []
    thread = threading.Thread(target=_read_until_data_line, args=(client, received), daemon=True)
    thread.start()

    deadline = time.monotonic() + _SSE_READ_TIMEOUT
    while bus.subscriber_count() < 1 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert bus.subscriber_count() == 1

    bus.publish("s1", TypingEvent())  # não deve aparecer no painel
    bus.publish("s1", HandoffEvent(card=handoff_card))

    thread.join(timeout=_SSE_READ_TIMEOUT)

    assert not thread.is_alive()
    assert received[0] == "event: handoff"
    assert json.loads(received[1].removeprefix("data:").strip()) == {"card": handoff_card}


def test_events_client_disconnect_does_not_crash_the_server(tmp_path: Path) -> None:
    bus = InProcessEventBus()
    app = create_app(event_bus=bus, frontend_build_dir=tmp_path / "no-build-here")
    client = TestClient(app)

    with client.stream("GET", "/events") as response:
        deadline = time.monotonic() + _SSE_READ_TIMEOUT
        while bus.subscriber_count() < 1 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert response.status_code == 200
        assert bus.subscriber_count() == 1
    # Sai do `with`: a conexão fecha como se o cliente tivesse caído.

    deadline = time.monotonic() + _SSE_READ_TIMEOUT
    while bus.subscriber_count() != 0 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert bus.subscriber_count() == 0

    # O servidor segue de pé e respondendo outras rotas normalmente.
    assert client.get("/health").status_code == 200


def _drain_lines(response: Any, out: list[str]) -> None:
    for line in response.iter_lines():
        out.append(line)


def test_events_stream_ends_when_server_shutdown_is_signaled(tmp_path: Path) -> None:
    """H2b (#35): `SIGTERM` com o painel aberto não pode travar o uvicorn em "Waiting
    for connections to close" — o stream de `/events` precisa sair sozinho assim que o
    PRÓPRIO servidor sinaliza desligamento, sem esperar o cliente cair. `client.portal`
    (anyio) é a forma thread-safe de sinalizar o `asyncio.Event` de dentro do loop que
    está servindo o stream, sem fechar o transporte (que simularia desconexão do
    cliente, já coberto pelo teste acima, em vez de shutdown do servidor)."""
    bus = InProcessEventBus()
    app = create_app(event_bus=bus, frontend_build_dir=tmp_path / "no-build-here")

    with TestClient(app) as client:
        with client.stream("GET", "/events") as response:
            deadline = time.monotonic() + _SSE_READ_TIMEOUT
            while bus.subscriber_count() < 1 and time.monotonic() < deadline:
                time.sleep(0.01)
            assert response.status_code == 200
            assert bus.subscriber_count() == 1

            out: list[str] = []
            reader = threading.Thread(target=_drain_lines, args=(response, out), daemon=True)
            reader.start()

            assert client.portal is not None
            client.portal.call(app.state.shutdown_event.set)

            reader.join(timeout=_SSE_READ_TIMEOUT)
            assert not reader.is_alive(), "o stream /events deveria terminar ao sinal de shutdown"

        deadline = time.monotonic() + _SSE_READ_TIMEOUT
        while bus.subscriber_count() != 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert bus.subscriber_count() == 0


def _settings_with_panel_token(token: str) -> Settings:
    return Settings.from_env(
        {
            "NOW": "2026-06-18T13:00:00-07:00",
            "BUSINESS_TZ": "America/Phoenix",
            "AGENT_MODE": "scripted",
            "PANEL_API_TOKEN": token,
        }
    )


def test_panel_routes_are_open_without_a_configured_token(tmp_path: Path) -> None:
    """Sem `PANEL_API_TOKEN`, a guarda não bloqueia nada — comportamento de
    desenvolvimento/teste local (SEC1, #55)."""
    app = create_app(settings=_golden_settings(), frontend_build_dir=tmp_path / "no-build-here")
    client = TestClient(app)

    assert client.get("/appointments").status_code == 200
    assert client.get("/handoffs").status_code == 200


def test_panel_routes_reject_missing_token_once_configured(tmp_path: Path) -> None:
    app = create_app(
        settings=_settings_with_panel_token("s3cr3t"),
        frontend_build_dir=tmp_path / "no-build-here",
    )
    client = TestClient(app)

    for path in ("/appointments", "/handoffs", "/events"):
        response = client.get(path)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthorized"


def test_panel_routes_reject_a_wrong_token(tmp_path: Path) -> None:
    app = create_app(
        settings=_settings_with_panel_token("s3cr3t"),
        frontend_build_dir=tmp_path / "no-build-here",
    )
    client = TestClient(app)

    response = client.get(
        "/appointments", headers={"Authorization": "Bearer wrong-token"}
    )

    assert response.status_code == 401



# O caso de `Authorization` não ASCII (`hmac.compare_digest` levanta `TypeError`
# em `str` fora de ASCII — achado da revisão do #55) não dá para testar por aqui:
# o httpx do `TestClient` recusa mandar um header `str` fora de ASCII antes mesmo
# de abrir a conexão (`UnicodeEncodeError` no próprio cliente de teste), embora um
# cliente HTTP real possa mandar esses bytes (o Starlette então decodifica como
# latin-1). Coberto direto em `test_panel_auth.py`, chamando a dependência sem
# passar pelo HTTP.


def test_panel_routes_accept_the_correct_bearer_token(tmp_path: Path) -> None:
    app = create_app(
        settings=_settings_with_panel_token("s3cr3t"),
        appointment_repo=_seeded_appointment_repo(),
        handoff_repo=_seeded_handoff_repo(),
        frontend_build_dir=tmp_path / "no-build-here",
    )
    client = TestClient(app)
    headers = {"Authorization": "Bearer s3cr3t"}

    assert client.get("/appointments", headers=headers).status_code == 200
    assert client.get("/handoffs", headers=headers).status_code == 200


def test_health_and_chat_never_require_the_panel_token(tmp_path: Path) -> None:
    """`/health` e `/chat` precisam ficar públicos mesmo com `PANEL_API_TOKEN`
    configurado (decisão do PM no #55: orquestradores checam saúde sem credencial,
    e o chat é o canal público da demo)."""
    app = create_app(
        settings=_settings_with_panel_token("s3cr3t"),
        frontend_build_dir=tmp_path / "no-build-here",
    )
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    response = client.post("/chat", json={"session_id": "demo-session", "message": "Hi"})
    assert response.status_code == 200
