FROM --platform=linux/amd64 node:22-alpine

WORKDIR /usr/src/app

COPY . .

RUN if [ -f "src/payment/package.json" ]; then \
      cp -a src/payment/. .; \
    fi && \
    npm ci --omit=dev

ENV OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    PAYMENT_PORT=50051

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
