# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 python:3.12-slim AS base

# Install build dependencies (gcc etc. may be needed for some wheels)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /usr/src/app/src/recommendation

# Copy dependency manifest first for better layer caching
COPY src/recommendation/requirements.txt ./requirements.txt

# Create virtual environment, install dependencies, and set up OTel auto-instrumentation
RUN python -m venv venv \
    && . venv/bin/activate \
    && pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

# Ensure venv binaries are used by default
ENV PATH="/usr/src/app/src/recommendation/venv/bin:$PATH"

# Copy the rest of the service source code
COPY src/recommendation/ ./

# Required environment variables (values expected to be overridden at runtime)
ENV OTEL_SERVICE_NAME="recommendation" \
    OTEL_EXPORTER_OTLP_ENDPOINT="http://otel-collector:4317" \
    RECOMMENDATION_PORT="8085" \
    PRODUCT_CATALOG_ADDR="product-catalog:3550"

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
