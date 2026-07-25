FROM node:22-alpine AS build

WORKDIR /usr/src/app

COPY src/payment/package.json src/payment/package-lock.json ./

RUN npm ci --omit=dev

FROM node:22-alpine

WORKDIR /usr/src/app

COPY --from=build /usr/src/app/node_modules ./node_modules
COPY pb/demo.proto ./
COPY src/payment/ ./

EXPOSE 50051

ENTRYPOINT [ "node", "--require", "./opentelemetry.js", "index.js" ]
