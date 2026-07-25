# syntax=docker/dockerfile:1
FROM --platform=linux/amd64 python:3.12-slim AS base

WORKDIR /usr/src/app/

# Copy dependency manifest first for better layer caching
COPY src/recommendation/requirements.txt ./

# Build: create venv, install deps, bootstrap otel instrumentation
RUN python -m venv venv && \
    . venv/bin/activate && \
    pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    opentelemetry-bootstrap -a install

# Copy the rest of the service source
COPY src/recommendation/ ./

ENV PATH="/usr/src/app/venv/bin:${PATH}"

# Required environment variables (defaults can be overridden at runtime)
ENV OTEL_SERVICE_NAME="recommendation" \
    OTEL_EXPORTER_OTLP_ENDPOINT="" \
    RECOMMENDATION_PORT="8085" \
    PRODUCT_CATALOG_ADDR=""

EXPOSE 8085

ENTRYPOINT ["opentelemetry-instrument"]
CMD ["python", "recommendation_server.py"]
