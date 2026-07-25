# Copyright The OpenTelemetry Authors
# SPDX-License-Identifier: Apache-2.0

# ---------- Build stage: install production dependencies ----------
FROM node:22-alpine AS build

WORKDIR /usr/src/app

COPY src/payment/package.json src/payment/package-lock.json ./

RUN npm ci --omit=dev

# ---------- Runtime stage ----------
FROM node:22-alpine

ENV NODE_ENV=production

WORKDIR /usr/src/app

COPY --chown=node:node --from=build /usr/src/app/node_modules ./node_modules
COPY --chown=node:node src/payment/ ./
COPY --chown=node:node pb/demo.proto ./demo.proto

USER node

ENV PAYMENT_PORT=50051

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
