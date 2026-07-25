# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 python:3.12-slim AS base

# System deps needed for building some python packages
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /usr/src/app/recommendation

# Copy dependency manifest first for better layer caching
COPY src/recommendation/requirements.txt ./requirements.txt

# Build: create venv, install deps, bootstrap OpenTelemetry instrumentation
RUN python -m venv venv \
    && . venv/bin/activate \
    && pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

# Make venv the default python/pip on PATH
ENV PATH="/usr/src/app/recommendation/venv/bin:$PATH"

# Copy the rest of the service source
COPY src/recommendation/ ./

# Required environment variables (defaults can be overridden at runtime)
ENV OTEL_SERVICE_NAME=recommendation
ENV OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317
ENV RECOMMENDATION_PORT=8085
ENV PRODUCT_CATALOG_ADDR=product-catalog:8080

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
