FROM --platform=linux/amd64 node:22-slim AS deps

WORKDIR /app

COPY src/payment/package.json src/payment/package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force

FROM --platform=linux/amd64 node:22-slim

ENV NODE_ENV=production \
    OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    PAYMENT_PORT=50051

WORKDIR /app

COPY --from=deps /app/node_modules ./node_modules
COPY src/payment/ ./
COPY pb/demo.proto ./demo.proto

EXPOSE 50051

USER node

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
