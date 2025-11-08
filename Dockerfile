# ============================================
# Stage 1: Builder - Dependencies kurulumu
# ============================================
FROM python:3.10-slim AS builder

WORKDIR /app

# Install uv ve gerekli build araçları
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    curl \
    build-essential \
    && curl -LsSf https://astral.sh/uv/install.sh | sh \
    && rm -rf /var/lib/apt/lists/*

ENV PATH="/root/.cargo/bin:${PATH}"

# Copy dependency files
COPY pyproject.toml uv.lock* ./

# Install Python dependencies with uv
RUN uv sync --frozen --no-dev

# ============================================
# Stage 2: Runtime - Final production image
# ============================================
FROM python:3.10-slim AS runtime

WORKDIR /app

# Install sadece runtime dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    libgl1-mesa-glx \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Copy uv binary from builder
COPY --from=builder /root/.cargo/bin/uv /usr/local/bin/uv

# Copy virtual environment from builder
COPY --from=builder /app/.venv /app/.venv

# Copy pyproject.toml (uv run için gerekli)
COPY pyproject.toml ./
COPY uv.lock* ./

# Copy source code
COPY src/ ./src/

# Create storage directory
RUN mkdir -p /tmp/circular_detector_storage

# Set environment variables for uv
ENV PATH="/app/.venv/bin:${PATH}"
ENV VIRTUAL_ENV="/app/.venv"
ENV UV_PROJECT_ENVIRONMENT="/app/.venv"

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8000/health')"

# Run the application with uv
CMD ["uv", "run", "uvicorn", "circular_detector.service:app", "--host", "0.0.0.0", "--port", "8000"]