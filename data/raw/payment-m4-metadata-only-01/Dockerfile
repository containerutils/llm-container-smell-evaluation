# syntax=docker/dockerfile:1

###############################################################################
# Build stage: install production dependencies
###############################################################################
FROM --platform=linux/amd64 node:22-alpine AS build

WORKDIR /usr/src/app

# Copy dependency manifests first to leverage Docker layer caching
COPY package.json package-lock.json ./

# Documented build command: install locked production dependencies only
RUN npm ci --omit=dev

###############################################################################
# Runtime stage
###############################################################################
FROM --platform=linux/amd64 node:22-alpine

ENV NODE_ENV=production \
    OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    PAYMENT_PORT=50051

WORKDIR /usr/src/app

# Bring in the production node_modules from the build stage
COPY --from=build /usr/src/app/node_modules ./node_modules

# Copy the service source code (index.js, opentelemetry.js, protos, etc.)
COPY . .

# Run as the unprivileged node user
USER node

# gRPC service port
EXPOSE 50051

# Documented startup command
CMD ["node", "--require", "./opentelemetry.js", "index.js"]
