FROM node:22-alpine

WORKDIR /usr/src/app

ENV PAYMENT_PORT=50051

COPY package*.json ./

RUN npm ci --omit=dev

COPY . .

EXPOSE 50051

CMD ["node", "--require", "./opentelemetry.js", "index.js"]
