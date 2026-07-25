# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 python:3.12-slim AS base

WORKDIR /usr/src/app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
    && rm -rf /var/lib/apt/lists/*

COPY src/recommendation/ ./

RUN python -m venv venv && \
    . venv/bin/activate && \
    pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    opentelemetry-bootstrap -a install

ENV PATH="/usr/src/app/venv/bin:${PATH}"

ENV OTEL_SERVICE_NAME="" \
    OTEL_EXPORTER_OTLP_ENDPOINT="" \
    RECOMMENDATION_PORT=8085 \
    PRODUCT_CATALOG_ADDR=""

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
