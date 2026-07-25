FROM --platform=linux/amd64 node:22-alpine AS builder

WORKDIR /usr/src/app

COPY package*.json ./

RUN npm ci --omit=dev

COPY . .

FROM --platform=linux/amd64 node:22-alpine AS runner

WORKDIR /usr/src/app

COPY --from=builder /usr/src/app ./

ENV OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    PAYMENT_PORT=50051

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
