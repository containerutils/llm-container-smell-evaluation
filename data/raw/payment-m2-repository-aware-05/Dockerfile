# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 node:22-slim AS build

WORKDIR /usr/src/app/

COPY src/payment/package.json src/payment/package-lock.json ./

RUN npm ci --omit=dev

FROM --platform=linux/amd64 node:22-slim

WORKDIR /usr/src/app/

COPY --from=build /usr/src/app/node_modules ./node_modules
COPY src/payment/ ./
COPY pb/demo.proto ./demo.proto

ENV OTEL_SERVICE_NAME=payment
ENV OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317
ENV PAYMENT_PORT=50051

EXPOSE ${PAYMENT_PORT}

ENTRYPOINT ["node", "--require", "./opentelemetry.js", "index.js"]
