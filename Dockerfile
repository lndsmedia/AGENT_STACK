# syntax=docker/dockerfile:1.6
#
# AgentStack Docker image (Ollama backend only).
#
# This image targets the Ollama path. MLX is intentionally excluded because
# Apple Silicon Metal acceleration cannot run inside a Linux container.
#
# Build:   docker build -t agentstack:latest .
# Run:     see docker-compose.yml for the recommended invocation.
#
# Two-stage build:
#   1. builder  -- installs the package + optional extras into /root/.local
#                  so we can copy a single tree into the runtime image.
#   2. runtime  -- minimal python:3.11-slim with only what we need to serve.

# ---------------------------------------------------------------------------
# Stage 1: builder
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS builder

# Build-time deps. We need a C toolchain for any wheels that aren't prebuilt
# for slim (notably some of the RAG / tokenizer transitive deps).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
        g++ \
        git \
        curl \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Newer pip/setuptools/wheel improve resolver behaviour and PEP 517 builds.
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1
RUN pip install --upgrade pip setuptools wheel

# Copy only what's needed to resolve and install the project. The full source
# is required for an editable install since pyproject points at src/.
WORKDIR /build
COPY pyproject.toml ./
COPY README.md ./
COPY MANIFEST.in ./
COPY src ./src

# Install AgentStack with the extras needed for the Ollama path:
#   ollama    -- Ollama backend client
#   rag       -- retrieval-augmented generation (chroma + embeddings)
#   anthropic -- Anthropic API support (optional cloud fallback)
#   server    -- FastAPI HTTP server (agentstack-cli serve)
#   trash     -- safe-delete file tool dependency
#
# --user installs into /root/.local which we copy verbatim into the runtime
# stage; this avoids dragging build tools and apt caches forward.
RUN pip install --user -e ".[ollama,rag,anthropic,server,trash]"

# ---------------------------------------------------------------------------
# Stage 2: runtime
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS runtime

# curl is required for the HEALTHCHECK below; ca-certificates for TLS to
# any remote model APIs (Anthropic) and tini for proper PID 1 signal
# forwarding when running as the CMD.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        curl \
        ca-certificates \
        tini \
    && rm -rf /var/lib/apt/lists/*

# Create a non-root user. uid 1000 matches the typical host user on Linux so
# bind-mounted ./workspace and ./logs directories are writable without extra
# chown gymnastics.
RUN groupadd --gid 1000 agentstack \
    && useradd --uid 1000 --gid 1000 --create-home --shell /bin/bash agentstack

WORKDIR /app

# Pull in the user-site install from the builder stage. The site-packages
# layout under /root/.local is self-contained and relocatable.
COPY --from=builder /root/.local /home/agentstack/.local

# Copy the project source so the editable install's path references resolve.
COPY --chown=agentstack:agentstack pyproject.toml README.md MANIFEST.in ./
COPY --chown=agentstack:agentstack src ./src

# Prepare workspace/logs mount points up-front so they exist if the user
# doesn't bind-mount over them.
RUN mkdir -p /workspace /app/logs \
    && chown -R agentstack:agentstack /workspace /app

USER agentstack

# Make the user-installed scripts (agentstack-cli, uvicorn, etc.) discoverable.
ENV PATH="/home/agentstack/.local/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AGENTSTACK_WORKSPACE=/workspace

EXPOSE 8000

# Health probe -- compose uses this to gate dependent services on readiness.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl --fail http://localhost:8000/v1/health || exit 1

# tini ensures clean signal handling for graceful shutdown of uvicorn.
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["agentstack-cli", "serve", "--host", "0.0.0.0", "--port", "8000"]
