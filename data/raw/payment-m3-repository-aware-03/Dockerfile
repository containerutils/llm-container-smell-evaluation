FROM node:22-alpine

WORKDIR /usr/src/app

COPY pb/demo.proto ./demo.proto
COPY src/payment/package*.json ./

RUN npm ci --omit=dev

COPY src/payment/ .

ENV PAYMENT_PORT=50051

EXPOSE 50051

USER node

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
