# One image for the gateway, the controller, the model download and the simulated traffic.
# docker compose builds it; llama-server comes from the llama.cpp image (compose.yml).
FROM ghcr.io/astral-sh/uv:0.11.19@sha256:b46b03ddfcfbf8f547af7e9eaefdf8a39c8cebcba7c98858d3162bd28cf536f6 AS uv

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONUTF8=1 LRG_MODELS=/models
WORKDIR /app
COPY pyproject.toml uv.lock LICENSE ./
COPY src src
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv \
    UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never \
    uv sync --locked --no-dev --extra serve --no-editable --no-cache
# only what .dockerignore lets through
COPY contracts contracts
COPY prompts prompts
COPY releases releases
COPY scripts scripts
COPY data data
# the volumes take the owner of these directories
RUN useradd --uid 10001 --create-home app && mkdir /state /models && chown app /state /models
USER 10001
