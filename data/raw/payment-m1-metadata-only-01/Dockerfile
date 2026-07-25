FROM --platform=linux/amd64 node:22-bookworm-slim AS deps

WORKDIR /app

COPY src/payment/package.json src/payment/package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force

FROM --platform=linux/amd64 node:22-bookworm-slim

ENV NODE_ENV=production \
    OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318 \
    PAYMENT_PORT=50051

WORKDIR /app

COPY --chown=node:node src/payment/. ./
COPY --from=deps --chown=node:node /app/node_modules ./node_modules

EXPOSE 50051

USER node

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
