# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 python:3.12-slim-bookworm AS builder

WORKDIR /app

COPY src/recommendation/requirements.txt ./requirements.txt

RUN python -m venv /app/venv \
    && /app/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /app/venv/bin/pip install --no-cache-dir -r requirements.txt \
    && /app/venv/bin/opentelemetry-bootstrap -a install

FROM --platform=linux/amd64 python:3.12-slim-bookworm

RUN groupadd --system app && useradd --system --gid app app

WORKDIR /app

COPY --from=builder /app/venv /app/venv
COPY src/recommendation/ ./

ENV PATH="/app/venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    RECOMMENDATION_PORT=8085

USER app

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
