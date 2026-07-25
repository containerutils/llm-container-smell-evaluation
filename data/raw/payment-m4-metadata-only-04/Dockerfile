# syntax=docker/dockerfile:1

# ---------- Dependency install stage ----------
FROM --platform=linux/amd64 node:22-alpine AS deps

WORKDIR /app

COPY src/payment/package.json src/payment/package-lock.json ./

RUN npm ci --omit=dev

# ---------- Runtime stage ----------
FROM --platform=linux/amd64 node:22-alpine

ENV NODE_ENV=production

WORKDIR /app

COPY --from=deps /app/node_modules ./node_modules
COPY src/payment/ ./

RUN chown -R node:node /app
USER node

# Required at runtime:
#   OTEL_SERVICE_NAME
#   OTEL_EXPORTER_OTLP_ENDPOINT
#   PAYMENT_PORT

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
