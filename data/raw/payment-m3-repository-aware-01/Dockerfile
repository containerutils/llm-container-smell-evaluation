FROM node:22-alpine AS builder

WORKDIR /usr/src/app

COPY src/payment/package*.json ./

RUN npm ci --omit=dev

FROM node:22-alpine AS runner

WORKDIR /usr/src/app

ENV NODE_ENV=production
ENV PAYMENT_PORT=50051

COPY --chown=node:node --from=builder /usr/src/app/node_modules ./node_modules
COPY --chown=node:node src/payment/ ./
COPY --chown=node:node pb/demo.proto ./demo.proto
COPY --chown=node:node pb/demo.proto ./pb/demo.proto

USER node

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
