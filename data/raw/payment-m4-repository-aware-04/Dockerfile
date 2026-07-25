# syntax=docker/dockerfile:1

# ---- Dependencies stage ----
FROM --platform=linux/amd64 node:22-alpine AS deps
WORKDIR /app
COPY src/payment/package.json src/payment/package-lock.json ./
RUN npm ci --omit=dev

# ---- Runtime stage ----
FROM --platform=linux/amd64 node:22-alpine
ENV NODE_ENV=production \
    PAYMENT_PORT=50051
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY src/payment/ ./
COPY pb/demo.proto ./demo.proto
USER node
EXPOSE 50051
CMD ["node", "--require", "./opentelemetry.js", "index.js"]
