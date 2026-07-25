FROM node:22-alpine

WORKDIR /usr/src/app

COPY src/payment/package*.json ./

RUN npm ci --omit=dev

COPY src/payment/ .
COPY pb/demo.proto ./demo.proto

ENV PAYMENT_PORT=50051

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
