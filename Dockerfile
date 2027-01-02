# syntax=docker/dockerfile:1
#
# Imagem de produção (DK1, #53): API + chat + painel + build web, mesma origem.
# Layout exigido pelo código (resolvido por __file__): /app/backend/src e
# /app/frontend/build/web. Build só no CI (nunca no servidor). Sem segredo na imagem:
# ANTHROPIC_API_KEY etc. entram só em runtime, por variável de ambiente.
#
#   docker build -t barber-demo:local .
#   docker run --rm -p 8000:8000 -e AGENT_MODE=scripted barber-demo:local

ARG PYTHON_IMAGE=python:3.12-slim-bookworm
ARG FLUTTER_VERSION=3.47.9
ARG UV_VERSION=0.10.2

# ---------------------------------------------------------------- uv (binário)
FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

# ------------------------------------------------- 1) frontend: Flutter Web build
FROM debian:bookworm-slim AS flutter-build
ARG FLUTTER_VERSION
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates git curl unzip xz-utils libglu1-mesa
ENV FLUTTER_ROOT=/opt/flutter \
    PATH=/opt/flutter/bin:$PATH \
    FLUTTER_SUPPRESS_ANALYTICS=true \
    CI=true
# Versão fixada pela tag do Flutter (a mesma do CI J3 e do pubspec).
RUN git clone --depth 1 --branch "${FLUTTER_VERSION}" \
      https://github.com/flutter/flutter.git "${FLUTTER_ROOT}" \
    && git config --global --add safe.directory "${FLUTTER_ROOT}" \
    && flutter config --no-analytics --enable-web \
    && flutter precache --web
WORKDIR /src/frontend
COPY frontend/pubspec.yaml frontend/pubspec.lock ./
RUN --mount=type=cache,target=/root/.pub-cache \
    flutter pub get --enforce-lockfile
COPY frontend/ ./
# BACKEND=http e API_BASE_URL vazio: o web fala com a API da mesma origem.
# --no-web-resources-cdn: nada vem de CDN em runtime (igual ao `make web-build`).
RUN --mount=type=cache,target=/root/.pub-cache \
    flutter build web --release --no-web-resources-cdn --no-source-maps \
      --no-wasm-dry-run --dart-define=BACKEND=http --dart-define=API_BASE_URL=

# ------------------------------------- 2) backend: venv só com grupos de runtime
FROM ${PYTHON_IMAGE} AS py-deps
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app/backend
# `dependencies = []` no projeto: o runtime vive nos dependency-groups. O `dev`
# (test/lint/typecheck/arch) e o `mcp` (não importado pelo código hoje) ficam fora.
# O projeto em si não é instalado: o código roda de /app/backend/src via PYTHONPATH.
RUN --mount=type=bind,source=backend/pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=backend/uv.lock,target=uv.lock \
    --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-default-groups --no-install-project \
      --group fastapi --group anthropic --group langchain \
      --group psycopg --group pgvector --group embeddings

# ------------------------------------ 3) modelo de embeddings assado na imagem
# Camada própria: só é refeita se o código dos embeddings mudar (o modelo tem ~2 GB).
# O caminho do cache deriva de __file__ (backend/.cache/fastembed), por isso o mesmo
# layout /app/backend aqui.
FROM ${PYTHON_IMAGE} AS model
COPY --from=py-deps /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONPATH=/app/backend/src
COPY backend/src/barber_demo/__init__.py /app/backend/src/barber_demo/__init__.py
COPY backend/src/barber_demo/infrastructure/__init__.py \
     /app/backend/src/barber_demo/infrastructure/__init__.py
COPY backend/src/barber_demo/infrastructure/embeddings/ \
     /app/backend/src/barber_demo/infrastructure/embeddings/
RUN python -m barber_demo.infrastructure.embeddings.download

# ------------------------------------------------------------ 4) runtime não-root
FROM ${PYTHON_IMAGE} AS runtime
LABEL org.opencontainers.image.title="barber-demo" \
      org.opencontainers.image.description="Barber House Demo (demo with fictional data)"
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONPATH=/app/backend/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HUB_OFFLINE=1 \
    PORT=8000
RUN groupadd --system --gid 1001 app \
    && useradd --system --uid 1001 --gid app --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app/backend
COPY --link --from=py-deps /opt/venv /opt/venv
# Modelo antes do código: um deploy de código não invalida esta camada grande.
COPY --link --from=model --chown=1001:1001 /app/backend/.cache /app/backend/.cache
COPY --link --chown=1001:1001 backend/src ./src
COPY --link --chown=1001:1001 backend/kb ./kb
COPY --link --chown=1001:1001 backend/migrations ./migrations
COPY --link --from=flutter-build --chown=1001:1001 /src/frontend/build/web /app/frontend/build/web
USER 1001:1001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD ["python", "-c", "import os,sys,urllib.request as u; sys.exit(0 if u.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT','8000'), timeout=4).status == 200 else 1)"]
# Exec form (PID 1 = uvicorn recebe o SIGTERM). --timeout-graceful-shutdown 2: com
# /events ou /chat (SSE) abertos o shutdown travaria (H2b, #35). --no-proxy-headers
# (nunca --forwarded-allow-ips '*'): o IP do cliente vem de TRUSTED_PROXY_HOPS=1 atrás
# do Traefik (#55), configurado em runtime, não aqui.
CMD ["sh", "-c", "exec uvicorn barber_demo.interfaces.http.main:app --host 0.0.0.0 --port ${PORT} --no-proxy-headers --timeout-graceful-shutdown 2"]
