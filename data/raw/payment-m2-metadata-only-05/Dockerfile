# syntax=docker/dockerfile:1
FROM --platform=linux/amd64 node:22-slim AS base

WORKDIR /usr/src/app

# Copy dependency manifests and lock files
COPY src/payment/package.json src/payment/package-lock.json ./

# Install production dependencies
RUN npm ci --omit=dev

# Copy application source
COPY src/payment/ ./

# Environment variables required by the service
ENV OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    PAYMENT_PORT=50051

# Expose the gRPC service port
EXPOSE 50051

# Startup command
CMD ["node", "--require", "./opentelemetry.js", "index.js"]
