FROM node:22-alpine

WORKDIR /usr/src/app

COPY src/payment/package*.json ./

RUN npm ci --omit=dev

COPY src/payment/ ./
COPY pb/demo.proto ./demo.proto

ENV PAYMENT_PORT=50051 \
    OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317

EXPOSE 50051

USER node

ENTRYPOINT ["node", "--require", "./opentelemetry.js", "index.js"]
