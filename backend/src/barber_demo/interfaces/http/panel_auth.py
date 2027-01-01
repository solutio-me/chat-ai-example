"""Guarda de token do painel da equipe (SEC1, #55): `GET /appointments`, `/handoffs`
e `/events` exigem `Authorization: Bearer <token>` quando `PANEL_API_TOKEN` está
configurado. `/health` e `/chat` ficam de fora de propósito (decisão do PM no #55:
o chat é público e `/health` precisa responder sem credencial para orquestradores).

Sem `PANEL_API_TOKEN` configurado, a guarda não bloqueia nada — comportamento de
desenvolvimento/teste local (scripted, sem exposição pública).

IMPORTANTE (decisão do usuário após revisão, #55): o painel Flutter (SPA web) NÃO
manda este token — `String.fromEnvironment`/`--dart-define` embute qualquer valor
em texto puro no JS compilado, visível para quem inspeciona a página, então não
protegeria nada contra um usuário do navegador. Esta guarda serve só para acesso
direto à API (automação, outro serviço, teste manual), não para quem abre o painel
no navegador. Proteger o painel contra acesso público pelo navegador é tarefa da
borda (Traefik, faixa de rota só nos caminhos do painel) no CF1 (#56), não deste
guard em processo.

ATENÇÃO (operação): como o guard não distingue quem chama a rota, CONFIGURAR
`PANEL_API_TOKEN` com o painel Flutter real em uso QUEBRA o painel (ele nunca
manda o header, então recebe 401 também). Só configure esta variável num cenário
sem o painel SPA ativo (acesso só via automação/API); caso contrário, deixe vazia
e confie na proteção de borda do CF1.
"""

from __future__ import annotations

import hmac
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Header

from barber_demo.interfaces.http.errors import ApiError

_BEARER_PREFIX = "Bearer "

PanelAuthDependency = Callable[..., Coroutine[Any, Any, None]]


def build_panel_auth_dependency(panel_api_token: str | None) -> PanelAuthDependency:
    """Fábrica fechada sobre o token configurado (mesmo padrão dos outros `build_*`
    deste pacote: sem framework de DI, fechamento sobre a dependência já resolvida)."""

    async def _require_panel_token(
        authorization: str | None = Header(default=None),
    ) -> None:
        if not panel_api_token:
            return
        if authorization is None or not _matches(authorization, panel_api_token):
            raise ApiError(
                401,
                "unauthorized",
                "Token de acesso ao painel ausente ou inválido.",
            )

    return _require_panel_token


def _matches(authorization_header: str, expected_token: str) -> bool:
    if not authorization_header.startswith(_BEARER_PREFIX):
        return False
    provided = authorization_header[len(_BEARER_PREFIX) :]
    # `hmac.compare_digest`: comparação em tempo constante, para o token do painel
    # não vazar por um ataque de tempo (mesmo critério de "nenhuma credencial na
    # tela" do ticket, levado à comparação em si). Sempre em `bytes` (UTF-8), nunca
    # em `str`: `compare_digest` levanta `TypeError` em string não-ASCII (achado da
    # revisão do #55) — um header forjado com um caractere não-ASCII viraria 500 em
    # vez de 401.
    return hmac.compare_digest(provided.encode("utf-8"), expected_token.encode("utf-8"))
