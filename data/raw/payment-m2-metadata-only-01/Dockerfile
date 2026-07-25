# syntax=docker/dockerfile:1
FROM --platform=linux/amd64 node:22-slim

# Set working directory to the service path
WORKDIR /usr/src/app

# Copy dependency manifests and lock files first for caching
COPY src/payment/package.json src/payment/package-lock.json ./

# Install production dependencies only
RUN npm ci --omit=dev

# Copy the rest of the service source code
COPY src/payment/ ./

# Required environment variables (values supplied at runtime)
ENV OTEL_SERVICE_NAME=payment
ENV OTEL_EXPORTER_OTLP_ENDPOINT=""
ENV PAYMENT_PORT=50051

# Expose the gRPC service port
EXPOSE 50051

# Startup command as documented
CMD ["node", "--require", "./opentelemetry.js", "index.js"]
