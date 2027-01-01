"""Tratadores de erro HTTP: todo erro vira o envelope único `{"error":{"code","message"}}`
do contrato (`docs/api-contract.md` §5) — nunca stack trace nem segredo na resposta.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from barber_demo.interfaces.http.dto import ErrorBody, ErrorEnvelope

logger = logging.getLogger("barber_demo.http")


class ApiError(Exception):
    """Erro de aplicação com `code`/`message`/status HTTP já decididos pela rota.

    `headers`: opcional (ex.: `Retry-After` do rate limit, SEC1 #55) — repassado à
    resposta tal qual, nunca usado para nada além disso.
    """

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.headers = dict(headers) if headers is not None else None


def _envelope(code: str, message: str) -> dict[str, object]:
    return ErrorEnvelope(error=ErrorBody(code=code, message=message)).model_dump(mode="json")


def register_error_handlers(app: FastAPI) -> None:
    """Registra os tratadores em `app`. Chamado uma vez por `create_app`."""

    @app.exception_handler(ApiError)
    async def _handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(exc.code, exc.message),
            headers=exc.headers,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == status.HTTP_404_NOT_FOUND:
            return JSONResponse(
                status_code=404,
                content=_envelope("not_found", "A rota ou o recurso solicitado não existe."),
            )
        code = "invalid_request" if exc.status_code < 500 else "internal_error"
        detail = exc.detail if isinstance(exc.detail, str) else "Erro ao processar a requisição."
        return JSONResponse(status_code=exc.status_code, content=_envelope(code, detail))

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(_: Request, __: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=_envelope("invalid_request", "Requisição inválida."),
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Erro interno não tratado em %s %s", request.method, request.url.path
        )
        return JSONResponse(
            status_code=500,
            content=_envelope("internal_error", "Algo deu errado. Tente novamente."),
        )
