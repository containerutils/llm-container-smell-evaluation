# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 python:3.12-slim-bookworm AS builder

WORKDIR /usr/src/app

# Toolchain needed to build any non-wheel dependencies (e.g. grpcio sources)
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY src/recommendation/requirements.txt ./requirements.txt

RUN python -m venv venv \
    && ./venv/bin/pip install --no-cache-dir --upgrade pip \
    && ./venv/bin/pip install --no-cache-dir -r requirements.txt \
    && ./venv/bin/opentelemetry-bootstrap -a install

FROM --platform=linux/amd64 python:3.12-slim-bookworm

WORKDIR /usr/src/app

RUN groupadd --system app && useradd --system --gid app app

COPY --from=builder /usr/src/app/venv ./venv
COPY src/recommendation/ .

ENV PATH="/usr/src/app/venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    RECOMMENDATION_PORT=8085 \
    OTEL_SERVICE_NAME=recommendation

EXPOSE 8085

USER app

ENTRYPOINT ["opentelemetry-instrument", "python", "recommendation_server.py"]
