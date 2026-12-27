"""Serve o build estático do Flutter Web (`frontend/build/web`) na mesma origem, com
fallback de SPA: qualquer rota que não seja um arquivo do build nem uma rota da API
devolve `index.html`, para o roteador do Flutter decidir a tela.

Sem o build, a API sobe normalmente e só avisa — nunca falha (critério de aceite do H1:
"sem build do Flutter, o servidor sobe e avisa em vez de falhar").

Registrado **depois** das rotas da API em `create_app`: como é uma rota catch-all
(`/{full_path:path}`), se viesse antes ela interceptaria `/health`, `/appointments` etc.
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from starlette import status

logger = logging.getLogger("barber_demo.http")


def mount_frontend(app: FastAPI, build_dir: Path) -> None:
    index_file = build_dir / "index.html"
    if not build_dir.is_dir() or not index_file.is_file():
        logger.warning(
            "Build do Flutter Web não encontrado em %s — a API sobe sem servir o "
            "frontend (rode `make web-build` para gerá-lo).",
            build_dir,
        )

        @app.get("/", include_in_schema=False)
        async def _frontend_missing() -> JSONResponse:
            return JSONResponse(
                status_code=503,
                content={
                    "error": {
                        "code": "frontend_not_built",
                        "message": "O frontend ainda não foi compilado (`make web-build`).",
                    }
                },
            )

        return

    resolved_build_dir = build_dir.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    async def _spa_fallback(full_path: str) -> FileResponse:
        if full_path:
            candidate = (build_dir / full_path).resolve()
            is_inside_build_dir = (
                candidate == resolved_build_dir or resolved_build_dir in candidate.parents
            )
            if is_inside_build_dir and candidate.is_file():
                return FileResponse(candidate)
            if not is_inside_build_dir:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
        return FileResponse(index_file)
