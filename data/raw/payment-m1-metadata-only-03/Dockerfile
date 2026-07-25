FROM --platform=linux/amd64 node:22-slim

WORKDIR /app

ENV NODE_ENV=production \
    OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    PAYMENT_PORT=50051

COPY src/payment/package.json src/payment/package-lock.json ./

RUN npm ci --omit=dev \
    && npm cache clean --force

COPY src/payment/ ./

USER node

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
