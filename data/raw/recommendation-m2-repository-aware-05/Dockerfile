# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install build dependencies (some grpc/otel wheels may need compilation)
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc g++ make \
    && rm -rf /var/lib/apt/lists/*

# Copy only the recommendation service directory
COPY src/recommendation/ /app/

# Create virtual environment, install dependencies and bootstrap OTel instrumentation
RUN python -m venv venv \
    && . venv/bin/activate \
    && pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

ENV PATH="/app/venv/bin:$PATH"

# Required environment variables (values supplied at runtime)
ENV OTEL_SERVICE_NAME=recommendation \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    RECOMMENDATION_PORT=8085 \
    PRODUCT_CATALOG_ADDR=product-catalog:3550

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
