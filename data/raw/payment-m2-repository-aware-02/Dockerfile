# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 node:22-slim AS build

WORKDIR /usr/src/app/

# Install dependencies based on manifests only, to leverage layer caching
COPY src/payment/package.json src/payment/package-lock.json ./
RUN npm ci --omit=dev

# Copy service source
COPY src/payment/ ./

# Copy the shared proto definition required at runtime (loaded via protoLoader.loadSync('demo.proto'))
COPY pb/demo.proto ./demo.proto

FROM --platform=linux/amd64 node:22-slim AS release

ENV NODE_ENV=production \
    OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    PAYMENT_PORT=50051

WORKDIR /usr/src/app/

COPY --from=build /usr/src/app/ ./

EXPOSE ${PAYMENT_PORT}

ENTRYPOINT ["node", "--require", "./opentelemetry.js", "index.js"]
