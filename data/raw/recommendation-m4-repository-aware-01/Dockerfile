FROM --platform=linux/amd64 python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    OTEL_SERVICE_NAME=recommendation \
    RECOMMENDATION_PORT=8085

WORKDIR /app

COPY src/recommendation/requirements.txt ./requirements.txt

RUN python -m venv venv \
    && . venv/bin/activate \
    && pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

COPY src/recommendation/ ./

ENV PATH="/app/venv/bin:${PATH}"

EXPOSE 8085/tcp

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
