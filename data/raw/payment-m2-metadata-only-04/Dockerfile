# syntax=docker/dockerfile:1
FROM --platform=linux/amd64 node:22 AS build

WORKDIR /usr/src/app/

COPY src/payment/package.json src/payment/package-lock.json ./

RUN npm ci --omit=dev

FROM --platform=linux/amd64 node:22-slim AS release

WORKDIR /usr/src/app/

COPY --from=build /usr/src/app/node_modules ./node_modules
COPY src/payment/ ./

ENV OTEL_SERVICE_NAME=""
ENV OTEL_EXPORTER_OTLP_ENDPOINT=""
ENV PAYMENT_PORT=50051

EXPOSE ${PAYMENT_PORT}

ENTRYPOINT [ "node", "--require", "./opentelemetry.js", "index.js" ]
