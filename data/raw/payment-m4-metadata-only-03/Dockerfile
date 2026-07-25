# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force

FROM --platform=linux/amd64 node:22-alpine AS runtime
ENV NODE_ENV=production \
    PAYMENT_PORT=50051
WORKDIR /app
COPY . .
COPY --from=deps /app/node_modules ./node_modules
USER node
EXPOSE 50051
CMD ["node", "--require", "./opentelemetry.js", "index.js"]
