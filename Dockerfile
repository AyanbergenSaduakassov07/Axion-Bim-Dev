FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.6.5 /uv /uvx /bin/

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy
ENV UV_HTTP_TIMEOUT=300
ENV PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src/ ./src/
COPY standards/ ./standards/
RUN uv sync --frozen --no-dev
# Fail the build, not the container start, when a runtime dependency is missing.
RUN /app/.venv/bin/python -c "import axiom.api"

ENV PATH="/app/.venv/bin:$PATH"
ENV AXIOM_DATA_DIR="/data" \
    AXIOM_HOST="0.0.0.0"

RUN useradd --system --uid 10001 --no-create-home axiom && mkdir /data && chown axiom /data
USER axiom

VOLUME ["/data"]
EXPOSE 8000

CMD ["axiom", "serve", "--host", "0.0.0.0", "--port", "8000"]
