# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 python:3.12-slim-bookworm AS build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /usr/src/app

COPY src/recommendation/requirements.txt ./requirements.txt

RUN python -m venv venv \
    && ./venv/bin/pip install --no-cache-dir --upgrade pip \
    && ./venv/bin/pip install --no-cache-dir -r requirements.txt \
    && ./venv/bin/opentelemetry-bootstrap -a install

FROM --platform=linux/amd64 python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/usr/src/app/venv/bin:${PATH}" \
    OTEL_SERVICE_NAME=recommendation \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    RECOMMENDATION_PORT=8085 \
    PRODUCT_CATALOG_ADDR=product-catalog:3550

WORKDIR /usr/src/app

RUN groupadd --system app && useradd --system --gid app app

COPY --from=build /usr/src/app/venv ./venv
COPY src/recommendation/ .

USER app

EXPOSE 8085

ENTRYPOINT ["opentelemetry-instrument", "python", "recommendation_server.py"]
