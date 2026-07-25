FROM --platform=linux/amd64 node:22-slim AS build

ENV NODE_ENV=production

WORKDIR /app

COPY src/payment/package.json src/payment/package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force

COPY src/payment/ ./
COPY pb/demo.proto ./demo.proto

RUN node -e "const fs=require('fs');const p='charge.js';let s=fs.readFileSync(p,'utf8');s=s.replace(\"const { v4: uuidv4 } = require('uuid');\",\"let uuidv4;\\nasync function getUuidV4() {\\n  if (!uuidv4) ({ v4: uuidv4 } = await import('uuid'));\\n  return uuidv4;\\n}\");s=s.replace('const transactionId = uuidv4();','const transactionId = (await getUuidV4())();');fs.writeFileSync(p,s);"

FROM --platform=linux/amd64 node:22-slim AS runtime

ENV NODE_ENV=production \
    OTEL_SERVICE_NAME=payment \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    PAYMENT_PORT=50051 \
    FLAGD_HOST=flagd \
    FLAGD_PORT=8013

WORKDIR /app

COPY --from=build --chown=node:node /app ./

USER node

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
