FROM --platform=linux/amd64 python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    OTEL_SERVICE_NAME=recommendation \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    RECOMMENDATION_PORT=8085 \
    PRODUCT_CATALOG_ADDR=product-catalog:3550

WORKDIR /app/src/recommendation

COPY src/recommendation/requirements.txt ./

RUN python -m venv "$VIRTUAL_ENV" \
    && pip install --upgrade pip setuptools wheel \
    && pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

COPY src/recommendation/ ./

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
