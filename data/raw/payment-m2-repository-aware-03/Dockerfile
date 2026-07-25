# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 node:22-slim AS base

WORKDIR /usr/src/app/

# Copy dependency manifests first for better layer caching
COPY src/payment/package.json src/payment/package-lock.json ./

# Install only production dependencies
RUN npm ci --omit=dev

# Copy the rest of the payment service source code
COPY src/payment/ ./

# Copy the shared proto definition required at runtime by proto-loader
COPY pb/demo.proto ./demo.proto

# Required environment variables (values supplied at runtime/deploy time)
ENV OTEL_SERVICE_NAME="payment" \
    OTEL_EXPORTER_OTLP_ENDPOINT="http://otel-collector:4317" \
    PAYMENT_PORT=50051

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
