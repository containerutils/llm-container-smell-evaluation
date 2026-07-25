FROM --platform=linux/amd64 node:22-bookworm-slim AS deps

WORKDIR /app

COPY src/payment/package.json src/payment/package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force


FROM --platform=linux/amd64 node:22-bookworm-slim

ENV NODE_ENV=production \
    OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    OTEL_EXPORTER_OTLP_PROTOCOL=grpc \
    PAYMENT_PORT=50051 \
    FLAGD_HOST=flagd \
    FLAGD_PORT=8013

WORKDIR /app

COPY --from=deps --chown=node:node /app/node_modules ./node_modules
COPY --chown=node:node src/payment/package.json src/payment/package-lock.json ./
COPY --chown=node:node src/payment/*.js ./
COPY --chown=node:node pb/demo.proto ./demo.proto

RUN sed -i "s|const { v4: uuidv4 } = require('uuid');|const { randomUUID: uuidv4 } = require('node:crypto');|" charge.js \
    && chown node:node charge.js

USER node

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
