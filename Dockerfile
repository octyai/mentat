# syntax=docker/dockerfile:1

FROM python:3.12-slim AS base

WORKDIR /app

# Install system dependencies for scipy, numpy, lightgbm
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ libgomp1 && \
    rm -rf /var/lib/apt/lists/*

# Install uv for fast, lockfile-based installs
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy dependency files first for layer caching
COPY pyproject.toml uv.lock ./
COPY src/ src/

# Install the package (production only — no dev/test dependencies)
# Include dragonfly extra for crawler → Dragonfly publishing
RUN uv sync --no-dev --frozen --extra dragonfly

# Create data directories and home for uv cache, set ownership
RUN mkdir -p models /data && \
    groupadd -r mentat && useradd -r -g mentat -u 1000 -m mentat && \
    chown -R mentat:mentat /app /data

USER mentat

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/readyz')" || exit 1

CMD ["uv", "run", "uvicorn", "mentat.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
