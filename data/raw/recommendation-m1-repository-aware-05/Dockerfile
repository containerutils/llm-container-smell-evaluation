FROM --platform=linux/amd64 python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:${PATH}" \
    OTEL_SERVICE_NAME=recommendation \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    RECOMMENDATION_PORT=8085 \
    PRODUCT_CATALOG_ADDR=product-catalog:8080

WORKDIR /app/src/recommendation

COPY src/recommendation/requirements.txt ./

RUN python -m venv "${VIRTUAL_ENV}" \
    && pip install --upgrade pip setuptools wheel \
    && pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

COPY src/recommendation/ ./

RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8085

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 CMD python -c "import os, grpc; from grpc_health.v1 import health_pb2, health_pb2_grpc; ch=grpc.insecure_channel('127.0.0.1:'+os.environ.get('RECOMMENDATION_PORT','8085')); stub=health_pb2_grpc.HealthStub(ch); resp=stub.Check(health_pb2.HealthCheckRequest(), timeout=3); raise SystemExit(0 if resp.status == health_pb2.HealthCheckResponse.SERVING else 1)"

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
