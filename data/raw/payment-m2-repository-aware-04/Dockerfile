# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 node:22-slim AS base

ENV NODE_ENV=production

WORKDIR /usr/src/app

# Copy dependency manifests first to leverage Docker layer caching
COPY src/payment/package.json src/payment/package-lock.json ./

# Install only production dependencies as documented
RUN npm ci --omit=dev

# Copy the rest of the payment service source
COPY src/payment/ ./

# The service loads demo.proto relative to the process cwd, so make it available
COPY pb/demo.proto ./demo.proto

# Environment variables required at runtime (values supplied at deploy time)
ENV OTEL_SERVICE_NAME=payment
ENV OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317
ENV PAYMENT_PORT=50051

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
