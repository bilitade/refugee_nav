# ── Build stage: install dependencies ───────────────────────────────────────
FROM python:3.12-slim AS builder

WORKDIR /build

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock ./

# Install only production dependencies into /build/.venv
RUN uv sync --frozen --no-dev

# ── Runtime stage ────────────────────────────────────────────────────────────
FROM python:3.12-slim

WORKDIR /app

# Copy the pre-built virtual environment
COPY --from=builder /build/.venv /app/.venv

# Copy application source
COPY app ./app
COPY conftest.py ./

# Activate venv for all subsequent commands
ENV PATH="/app/.venv/bin:$PATH"

# Cloud Run sets PORT; default to 8080
ENV PORT=8080
EXPOSE 8080

# Health-check: Cloud Run expects a fast 200 at /
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:${PORT}/')" || exit 1

CMD ["sh", "-c", "streamlit run app/app.py --server.port=${PORT} --server.address=0.0.0.0 --browser.gatherUsageStats=false --server.headless=true"]
