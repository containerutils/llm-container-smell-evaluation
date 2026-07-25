# syntax=docker/dockerfile:1

# -----------------------------------------------------------------------------
# Build stage: create the virtualenv and install all Python dependencies,
# including the OpenTelemetry auto-instrumentation agent packages.
# -----------------------------------------------------------------------------
FROM --platform=linux/amd64 python:3.12-slim-bookworm AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Toolchain required to compile any source-only Python packages (e.g. grpcio)
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc g++ \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /usr/src/app

# python -m venv venv
RUN python -m venv venv
ENV PATH="/usr/src/app/venv/bin:${PATH}"

# pip install --no-cache-dir -r requirements.txt && opentelemetry-bootstrap -a install
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

# -----------------------------------------------------------------------------
# Runtime stage: minimal image containing only the virtualenv and service code.
# -----------------------------------------------------------------------------
FROM --platform=linux/amd64 python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/usr/src/app/venv/bin:${PATH}" \
    OTEL_SERVICE_NAME="recommendation" \
    RECOMMENDATION_PORT="8085"
    # OTEL_EXPORTER_OTLP_ENDPOINT and PRODUCT_CATALOG_ADDR are supplied at runtime

WORKDIR /usr/src/app

# Run the service as an unprivileged user
RUN groupadd --system app \
    && useradd --system --gid app --shell /usr/sbin/nologin app

# Copy the pre-built virtualenv from the builder stage
COPY --from=builder /usr/src/app/venv ./venv

# Copy the service source code (build context = src/recommendation)
COPY --chown=app:app . .

USER app

# gRPC service port
EXPOSE 8085

# opentelemetry-instrument python recommendation_server.py
ENTRYPOINT ["opentelemetry-instrument", "python", "recommendation_server.py"]
