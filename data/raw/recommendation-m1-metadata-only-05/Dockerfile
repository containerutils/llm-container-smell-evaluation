FROM --platform=linux/amd64 python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PATH="/opt/venv/bin:${PATH}" \
    OTEL_SERVICE_NAME="recommendation" \
    OTEL_EXPORTER_OTLP_ENDPOINT="http://otel-collector:4317" \
    RECOMMENDATION_PORT="8085" \
    PRODUCT_CATALOG_ADDR="product-catalog:3550"

WORKDIR /app

COPY src/recommendation/requirements.txt ./requirements.txt

RUN python -m venv /opt/venv \
    && pip install --upgrade pip setuptools wheel \
    && pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

COPY src/recommendation/ ./

RUN adduser --disabled-password --gecos "" --home /app appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
