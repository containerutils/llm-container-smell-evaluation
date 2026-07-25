FROM --platform=linux/amd64 node:22-slim AS deps

WORKDIR /app

COPY src/payment/package.json src/payment/package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force

FROM --platform=linux/amd64 node:22-slim AS runtime

ENV NODE_ENV=production \
    OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    PAYMENT_PORT=50051

WORKDIR /app

COPY --from=deps --chown=node:node /app/node_modules ./node_modules
COPY --chown=node:node src/payment/ ./
COPY --chown=node:node pb/demo.proto ./demo.proto

RUN sed -i "s/const { v4: uuidv4 } = require('uuid');/const { randomUUID: uuidv4 } = require('crypto');/" charge.js

USER node

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
