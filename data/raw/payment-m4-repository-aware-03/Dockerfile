# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 node:22-bookworm-slim AS deps
WORKDIR /usr/src/app
COPY src/payment/package.json src/payment/package-lock.json ./
RUN npm ci --omit=dev

FROM --platform=linux/amd64 node:22-bookworm-slim AS runtime
ENV NODE_ENV=production \
    PAYMENT_PORT=50051
WORKDIR /usr/src/app
COPY --from=deps /usr/src/app/node_modules ./node_modules
COPY src/payment/ ./
COPY pb/demo.proto ./demo.proto
USER node
EXPOSE 50051
CMD ["node", "--require", "./opentelemetry.js", "index.js"]
