# ==============================================================================
# Multi-Stage Production Dockerfile for AI Threat Detection Microservice
# Phase 12 — PKG-01, D-01, D-04, T-12-01, T-12-SC
# ==============================================================================

# Stage 1: Build & Dependency Wheel Isolation
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS builder

WORKDIR /build

# Install compilation prerequisites
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy dependency specifications (runtime subset only — no research stack)
COPY requirements-service.txt .

# Install dependencies into /root/.local to isolate from system Python
RUN pip install --no-cache-dir --user -r requirements-service.txt


# Stage 2: Hardened Runtime Container
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS runner

WORKDIR /app

# Install runtime utilities (curl for container healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create unprivileged system group and user (UID 10001, GID 10001) per D-04 and T-12-01
RUN groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -s /bin/false -M -d /home/appuser appuser && \
    mkdir -p /home/appuser/.local /app/saved_models && \
    chown -R appuser:appgroup /home/appuser /app

# Copy pre-built Python dependencies from builder stage
COPY --from=builder --chown=appuser:appgroup /root/.local /home/appuser/.local

# Copy application source code and pre-trained model weights (zero retraining per D-01)
COPY --chown=appuser:appgroup src/ /app/src/
COPY --chown=appuser:appgroup saved_models/ /app/saved_models/

# Environment configuration
ENV PATH="/home/appuser/.local/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8000 \
    MODEL_DIR=/app/saved_models

# Enforce non-root execution
USER 10001:10001

# Expose microservice HTTP & WebSocket port
EXPOSE 8000

# Container healthcheck monitoring endpoint
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Production ASGI server launch command.
# --ws-max-size stays in sync with MAX_WS_FRAME_BYTES so oversized frames are
# rejected before they are buffered by the application.
CMD ["sh", "-c", "exec uvicorn src.service.app:app --host 0.0.0.0 --port ${PORT:-8000} --ws-max-size ${MAX_WS_FRAME_BYTES:-1048576} --no-server-header"]

