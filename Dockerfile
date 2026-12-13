# syntax=docker/dockerfile:1
# MP UV Lamp QA — production image (served behind Caddy, see docker-compose.yml).

ARG PYTHON_IMAGE=python:3.14-slim
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.5.29

FROM ${UV_IMAGE} AS uv

# ---- build: resolve the locked runtime dependencies into /opt/venv
FROM ${PYTHON_IMAGE} AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# ---- runtime
FROM ${PYTHON_IMAGE}
LABEL org.opencontainers.image.title="MP UV Lamp QA" \
      org.opencontainers.image.description="MP UV lamp burn-in stabilization and degradation analysis" \
      org.opencontainers.image.vendor="Atlantium Technologies" \
      org.opencontainers.image.authors="Mike Kertser" \
      org.opencontainers.image.url="https://lampqa.atlantium.com"

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib

RUN useradd --system --no-create-home --shell /usr/sbin/nologin --uid 10001 lampqa
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
COPY --chown=root:root lamp_qa /app/lamp_qa
COPY --chown=root:root config /app/config

USER 10001:10001
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/health', timeout=4)"]
CMD ["python", "-m", "lamp_qa.server", "--host", "0.0.0.0", "--port", "8765"]
