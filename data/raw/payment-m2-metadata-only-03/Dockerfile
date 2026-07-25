# syntax=docker/dockerfile:1
FROM --platform=linux/amd64 node:22-slim

WORKDIR /usr/src/app

COPY src/payment/package.json src/payment/package-lock.json ./

RUN npm ci --omit=dev

COPY src/payment/ ./

ENV OTEL_SERVICE_NAME=payment
ENV OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317
ENV PAYMENT_PORT=50051

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
