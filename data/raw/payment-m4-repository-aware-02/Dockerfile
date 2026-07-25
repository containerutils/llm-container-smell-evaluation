# syntax=docker/dockerfile:1
FROM --platform=linux/amd64 node:22-alpine

ENV NODE_ENV=production

WORKDIR /usr/src/app

# Install production dependencies from the lock file
COPY src/payment/package.json src/payment/package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force

# Copy service source code
COPY src/payment/ ./

# The service loads the protobuf definition from the working directory
COPY pb/demo.proto ./demo.proto

# Drop to the unprivileged user bundled with the Node.js image
RUN chown -R node:node /usr/src/app
USER node

# Operational contract: gRPC service port
ENV PAYMENT_PORT=50051
EXPOSE 50051

# Documented startup command
CMD ["node", "--require", "./opentelemetry.js", "index.js"]
