FROM node:22-alpine AS builder

WORKDIR /usr/src/app

COPY pb/demo.proto ./
COPY src/payment/package*.json ./

RUN npm ci --omit=dev

COPY src/payment/ ./

FROM node:22-alpine

WORKDIR /usr/src/app

USER node

COPY --chown=node:node --from=builder /usr/src/app ./

ENV PAYMENT_PORT=50051 \
    OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
