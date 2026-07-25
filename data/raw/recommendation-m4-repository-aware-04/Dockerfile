# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /usr/src/app

# Install dependencies following the documented build command
COPY src/recommendation/requirements.txt ./requirements.txt
RUN python -m venv venv \
    && . ./venv/bin/activate \
    && pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

# Copy service sources (server, generated protobuf stubs, helpers)
COPY src/recommendation/ ./

# Put the virtualenv on PATH so opentelemetry-instrument is resolvable
ENV PATH="/usr/src/app/venv/bin:${PATH}" \
    RECOMMENDATION_PORT=8085

# gRPC service port
EXPOSE 8085

# Runtime configuration is supplied via environment variables:
#   OTEL_SERVICE_NAME, OTEL_EXPORTER_OTLP_ENDPOINT,
#   RECOMMENDATION_PORT, PRODUCT_CATALOG_ADDR
ENTRYPOINT ["opentelemetry-instrument", "python", "recommendation_server.py"]
