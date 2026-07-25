# syntax=docker/dockerfile:1
FROM --platform=linux/amd64 python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /usr/src/app/src/recommendation

COPY src/recommendation/requirements.txt ./requirements.txt

RUN python -m venv /usr/src/app/venv \
    && . /usr/src/app/venv/bin/activate \
    && pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

ENV PATH="/usr/src/app/venv/bin:$PATH"

COPY src/recommendation/ .

ENV OTEL_SERVICE_NAME="" \
    OTEL_EXPORTER_OTLP_ENDPOINT="" \
    RECOMMENDATION_PORT=8085 \
    PRODUCT_CATALOG_ADDR=""

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
