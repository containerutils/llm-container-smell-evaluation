FROM node:22-alpine

WORKDIR /usr/src/app

# Copy dependency manifests
COPY src/payment/package*.json ./

# Install production dependencies
RUN npm ci --omit=dev

# Copy application source code
COPY src/payment/ ./

# Expose service port
ENV PAYMENT_PORT=50051
EXPOSE 50051

# Start the service
CMD ["node", "--require", "./opentelemetry.js", "index.js"]
