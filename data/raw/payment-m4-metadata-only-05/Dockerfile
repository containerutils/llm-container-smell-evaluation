# syntax=docker/dockerfile:1

# ---------- Dependencies ----------
FROM --platform=linux/amd64 node:22-alpine AS deps

WORKDIR /usr/src/app

# Install production dependencies from the lock file
COPY src/payment/package.json src/payment/package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force

# ---------- Runtime ----------
FROM --platform=linux/amd64 node:22-alpine

ENV NODE_ENV=production \
    PAYMENT_PORT=50051 \
    OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317

WORKDIR /usr/src/app

# Bring in installed dependencies and application source
COPY --from=deps --chown=node:node /usr/src/app/node_modules ./node_modules
COPY --chown=node:node src/payment/ ./

USER node

# gRPC service port
EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
