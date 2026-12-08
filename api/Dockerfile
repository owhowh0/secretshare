# -----------------------------------------------------------------------------
# Stage 1: Dependency builder
# -----------------------------------------------------------------------------
FROM python:3.12-slim AS builder

WORKDIR /build

# Install build tools if packages need compiling
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment isolated in /opt/venv
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy ONLY requirements.txt to maximize Docker layer cache hits
COPY requirements.txt .

# Install dependencies without BuildKit-only cache mounts so classic Docker builders work too
RUN pip install --no-cache-dir --upgrade pip setuptools wheel && \
    pip install --no-cache-dir -r requirements.txt

# -----------------------------------------------------------------------------
# Stage 2: Lean runtime
# -----------------------------------------------------------------------------
FROM python:3.12-slim AS runner

WORKDIR /app

# Install minimal runtime dependencies (curl for healthcheck, libpq5 for PostgreSQL)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Standard Python + container-stack defaults (overridable at runtime)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    REDIS_URL="rediss://redis:6379/0" \
    TLS_CA_CERT="/certs/ca.crt" \
    KEYCLOAK_URL="http://keycloak:8080/keycloak"

# Create unprivileged system user for container security (never run as root)
RUN groupadd --system --gid 10001 appgroup && \
    useradd --system --uid 10001 --gid appgroup --no-create-home appuser

# Copy virtual environment from builder stage
COPY --from=builder /opt/venv /opt/venv

# Copy application source code with non-root ownership. alembic.ini comes too:
# migrations run on every container start (see CMD).
COPY --chown=appuser:appgroup ./app /app/app
COPY --chown=appuser:appgroup ./alembic.ini /app/alembic.ini

# Drop root privileges
USER appuser

# Expose default HTTP port
EXPOSE 8000

# Check API liveness. Deployment smoke tests use /health/ready for datastores.
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Apply pending migrations, then launch FastAPI via uvicorn. A failed migration
# stops the container instead of serving with a missing schema. exec lets the
# API server receive SIGTERM directly. app.server disables Uvicorn's proxy
# header parsing so TrustedProxyMiddleware can use TRUSTED_PROXIES.
CMD ["sh", "-c", "python -m app.db.migrate && exec python -m app.server"]
