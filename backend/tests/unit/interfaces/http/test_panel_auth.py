"""Testes de `build_panel_auth_dependency` (SEC1, #55) que não passam pelo
`TestClient`/httpx: um `Authorization` não ASCII nem chega a sair do cliente de
teste (httpx recusa um header `str` fora de ASCII antes de mandar a requisição),
mas o Starlette de verdade decodifica o header bruto como latin-1 e entrega um
`str` não ASCII à rota — por isso a dependência é chamada aqui diretamente, sem
HTTP no meio, para provar que ela nunca propaga o `TypeError` do `hmac.compare_digest`
em `str` (achado da revisão do #55).
"""

from __future__ import annotations

import pytest

from barber_demo.interfaces.http.errors import ApiError
from barber_demo.interfaces.http.panel_auth import build_panel_auth_dependency

pytestmark = pytest.mark.asyncio


async def test_no_token_configured_never_blocks() -> None:
    guard = build_panel_auth_dependency(None)

    await guard(authorization=None)
    await guard(authorization="Bearer whatever")


async def test_missing_authorization_header_is_401() -> None:
    guard = build_panel_auth_dependency("s3cr3t")

    with pytest.raises(ApiError) as excinfo:
        await guard(authorization=None)
    assert excinfo.value.status_code == 401
    assert excinfo.value.code == "unauthorized"


async def test_correct_bearer_token_passes() -> None:
    guard = build_panel_auth_dependency("s3cr3t")

    await guard(authorization="Bearer s3cr3t")


async def test_wrong_token_is_401() -> None:
    guard = build_panel_auth_dependency("s3cr3t")

    with pytest.raises(ApiError) as excinfo:
        await guard(authorization="Bearer wrong")
    assert excinfo.value.status_code == 401


async def test_missing_bearer_prefix_is_401() -> None:
    guard = build_panel_auth_dependency("s3cr3t")

    with pytest.raises(ApiError):
        await guard(authorization="s3cr3t")


async def test_non_ascii_header_is_401_not_a_crash() -> None:
    # `hmac.compare_digest` levanta `TypeError` se QUALQUER lado for `str` não
    # ASCII. Um `Authorization` assim (ex.: o Starlette decodificou bytes não
    # ASCII como latin-1) tem que virar 401 comum, nunca um 500.
    guard = build_panel_auth_dependency("s3cr3t")

    with pytest.raises(ApiError) as excinfo:
        await guard(authorization="Bearer tõken-não-ascii")
    assert excinfo.value.status_code == 401
    assert excinfo.value.code == "unauthorized"


async def test_non_ascii_expected_token_is_never_a_crash_either() -> None:
    guard = build_panel_auth_dependency("tõken-não-ascii")

    await guard(authorization="Bearer tõken-não-ascii")
    with pytest.raises(ApiError):
        await guard(authorization="Bearer wrong")
