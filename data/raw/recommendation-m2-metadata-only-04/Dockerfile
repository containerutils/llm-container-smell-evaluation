# syntax=docker/dockerfile:1
FROM --platform=linux/amd64 python:3.12-slim AS base

WORKDIR /usr/src/app/

# Copy dependency manifest
COPY src/recommendation/requirements.txt ./

# Build: create venv, install deps, bootstrap otel instrumentation
RUN python -m venv venv && \
    . venv/bin/activate && \
    pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    opentelemetry-bootstrap -a install

ENV PATH="/usr/src/app/venv/bin:$PATH"

# Copy the rest of the service source
COPY src/recommendation/ ./

ENV OTEL_SERVICE_NAME="" \
    OTEL_EXPORTER_OTLP_ENDPOINT="" \
    RECOMMENDATION_PORT=8085 \
    PRODUCT_CATALOG_ADDR=""

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
