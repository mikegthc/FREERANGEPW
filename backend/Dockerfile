# syntax=docker/dockerfile:1.7
##################################
# 1. builder – compile & install #
##################################
FROM python:3.13-slim AS builder

# ---- tooling & flags (build‑only) ----
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=on \
    PIP_NO_CACHE_DIR=1 \
    # compile .py to .pyc during install – speeds up cold‑start in containers
    UV_COMPILE_BYTECODE=1

# Build requirements that we *do not* want in the final image
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl && \
    rm -rf /var/lib/apt/lists/*

# Static uv binaries (≈1.5 MB)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app

# ---- install locked dependencies first (better layer‑cache hit rate) ----
COPY pyproject.toml uv.lock ./

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-dev  # prod deps only  :contentReference[oaicite:1]{index=1}

# ---- now add the rest of the source & install the project itself ----
COPY . /app
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

##################################
# 2. runtime – minimal footprint #
##################################
FROM python:3.13-slim AS runtime

RUN useradd -m -u 1000 appuser && \
    mkdir -p /home/appuser/.cache/uv && \
    chown -R appuser:appuser /home/appuser

# Runtime libs only (psycopg2 needs libpq5 but **not** the headers)
RUN apt-get update && \
    apt-get install -y --no-install-recommends libpq5 curl && \
    rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH="/app/src"

# Copy uv, site‑packages and wheels produced in builder
COPY --from=builder /bin/uv /bin/uv
COPY --from=builder /usr/local/lib/python3.13 /usr/local/lib/python3.13
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application source (already contains `.venv` metadata from uv)
WORKDIR /app
COPY --from=builder /app /app
RUN chown -R appuser:appuser /app

# ---- non‑root user ----
USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", \
    "--host", "0.0.0.0", "--port", "8000", \
    "--loop", "uvloop", "--reload"]
