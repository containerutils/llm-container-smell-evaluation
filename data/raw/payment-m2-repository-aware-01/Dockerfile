# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 node:22-slim AS build

WORKDIR /usr/src/app/

# Install dependencies based on manifest + lock file
COPY src/payment/package.json src/payment/package-lock.json ./
RUN npm ci --omit=dev

# Copy application source
COPY src/payment/ ./

# Copy the shared protobuf definition required at runtime (loaded via relative path "demo.proto")
COPY pb/demo.proto ./demo.proto

FROM --platform=linux/amd64 node:22-slim

WORKDIR /usr/src/app/

ENV NODE_ENV=production
ENV PAYMENT_PORT=50051

COPY --from=build /usr/src/app/ ./

EXPOSE ${PAYMENT_PORT}

ENTRYPOINT ["node", "--require", "./opentelemetry.js", "index.js"]
