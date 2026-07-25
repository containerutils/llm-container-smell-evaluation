# syntax=docker/dockerfile:1
FROM --platform=linux/amd64 node:22-slim

ENV OTEL_SERVICE_NAME="" \
    OTEL_EXPORTER_OTLP_ENDPOINT="" \
    PAYMENT_PORT=50051

WORKDIR /usr/src/app

COPY src/payment/package.json src/payment/package-lock.json ./

RUN npm ci --omit=dev

COPY src/payment/ ./

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
