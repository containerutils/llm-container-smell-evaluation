FROM --platform=linux/amd64 node:22-slim

ENV NODE_ENV=production \
    OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    PAYMENT_PORT=50051 \
    FLAGD_HOST=flagd \
    FLAGD_PORT=8013

WORKDIR /usr/src/app

COPY src/payment/package.json src/payment/package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force

COPY src/payment/ ./
COPY pb/demo.proto ./demo.proto

RUN sed -i "s/const { v4: uuidv4 } = require('uuid');/const { randomUUID: uuidv4 } = require('crypto');/" charge.js \
    && chown -R node:node /usr/src/app

USER node

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
