# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 python:3.12-slim AS base

WORKDIR /usr/src/app/

# Install build essentials required for some Python packages
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc \
    && rm -rf /var/lib/apt/lists/*

COPY src/recommendation/requirements.txt ./

RUN python -m venv venv && \
    . venv/bin/activate && \
    pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    opentelemetry-bootstrap -a install

ENV PATH="/usr/src/app/venv/bin:$PATH"

COPY src/recommendation/ .

ENV PYTHONUNBUFFERED=1

ENV OTEL_SERVICE_NAME=""
ENV OTEL_EXPORTER_OTLP_ENDPOINT=""
ENV RECOMMENDATION_PORT=8085
ENV PRODUCT_CATALOG_ADDR=""

EXPOSE 8085

ENTRYPOINT ["opentelemetry-instrument", "python", "recommendation_server.py"]
