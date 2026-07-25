# syntax=docker/dockerfile:1

# -----------------------------------------------------------------------------
# Dependencies stage: install production dependencies from lock file
# -----------------------------------------------------------------------------
FROM --platform=linux/amd64 node:22-alpine AS deps

WORKDIR /usr/src/app

COPY package.json package-lock.json ./

RUN npm ci --omit=dev

# -----------------------------------------------------------------------------
# Runtime stage
# -----------------------------------------------------------------------------
FROM --platform=linux/amd64 node:22-alpine

ENV NODE_ENV=production

WORKDIR /usr/src/app

COPY --from=deps /usr/src/app/node_modules ./node_modules
COPY . .

# Runtime configuration (overridable at container start)
ENV OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    PAYMENT_PORT=50051

EXPOSE 50051

USER node

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
