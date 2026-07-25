# syntax=docker/dockerfile:1

###########
# Builder #
###########
FROM python:3.12-slim-bookworm AS builder

# Toolchain for any source distributions lacking prebuilt wheels
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc g++ \
    && rm -rf /var/lib/apt/lists/*

# Isolated virtual environment (per documented build command)
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /usr/src/app

# Install service dependencies, then pull in the matching
# OpenTelemetry auto-instrumentation packages
COPY src/recommendation/requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

##########
# Runner #
##########
FROM python:3.12-slim-bookworm

WORKDIR /usr/src/app

# Pre-built virtual environment from the builder stage
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Service source code
COPY src/recommendation/ ./

# Runtime configuration (OTEL_EXPORTER_OTLP_ENDPOINT and
# PRODUCT_CATALOG_ADDR are supplied by the deployment environment)
ENV RECOMMENDATION_PORT=8085 \
    OTEL_SERVICE_NAME=recommendation

EXPOSE 8085

ENTRYPOINT ["opentelemetry-instrument", "python", "recommendation_server.py"]
