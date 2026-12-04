# uv comes from its own FROM stage, not `COPY --from=<image>`, so its version and digest sit on a
# FROM line that every Dockerfile updater (Renovate included) reads and bumps.
FROM ghcr.io/astral-sh/uv:0.13.7@sha256:96f40d3904aad8d0bd010539001d36c8e2188b981e1334471a90c4a1d93bb490 AS uv

# ── build stage ──────────────────────────────────────────────────────────────
FROM python:3.15-slim AS builder

COPY --from=uv /uv /usr/local/bin/uv

WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# ── runtime stage ─────────────────────────────────────────────────────────────
# Shared base for the api and worker targets below — neither the HTTP
# healthcheck nor a command belongs here since only api exposes a port.
FROM python:3.15-slim AS runtime

WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY backend/ .
# Single source of truth for the app version (see app/version.py) — this build
# needs repo-root context (not just backend/) to reach it.
COPY VERSION ./VERSION

ARG APP_COMMIT=unknown
ENV APP_COMMIT=${APP_COMMIT}

ENV PATH="/app/.venv/bin:$PATH"

# Run as non-root user for security hardening.
RUN groupadd --gid 1000 appgroup \
    && useradd --uid 1000 --gid appgroup --shell /bin/bash --no-create-home appuser \
    && chown -R appuser:appgroup /app

USER appuser

# ── api target ────────────────────────────────────────────────────────────────
FROM runtime AS api

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')"

# --no-proxy-headers keeps the socket peer as the client address: only the application decides
# whose X-Real-IP and X-Forwarded-Proto to believe (RATE_LIMIT_TRUSTED_PROXY_IP).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]

# ── worker target ─────────────────────────────────────────────────────────────
# Runs the durable outbox worker. It exposes no HTTP server, so liveness is
# checked via a heartbeat file the worker's loop touches each pass (see
# app/services/worker.py) rather than an HTTP probe. Keep the staleness threshold below
# in sync with HEARTBEAT_STALE_SECONDS there.
FROM runtime AS worker

HEALTHCHECK --interval=60s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import pathlib, sys, time; p = pathlib.Path('/tmp/worker-heartbeat'); sys.exit(0 if p.exists() and time.time() - p.stat().st_mtime < 600 else 1)"

CMD ["python", "-m", "app.services.worker"]
