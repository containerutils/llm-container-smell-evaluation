FROM --platform=linux/amd64 python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OTEL_SERVICE_NAME=recommendation \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    RECOMMENDATION_PORT=8085 \
    PRODUCT_CATALOG_ADDR=product-catalog:8080

COPY src/recommendation/requirements.txt ./

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

COPY src/recommendation/ ./

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
