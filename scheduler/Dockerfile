# Managed worker image for the weekly digest scheduler.
FROM ghcr.io/astral-sh/uv:0.11-debian-slim

# The worker's client reads the system CA certificates, which the base image does not ship.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && rm -rf /var/lib/apt/lists/*

ENV UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app
COPY . .
RUN uv sync --frozen --no-dev \
 && useradd --create-home --shell /usr/sbin/nologin worker \
 && chown -R worker:worker /app

USER worker

CMD ["python", "weekly_digest.py"]
