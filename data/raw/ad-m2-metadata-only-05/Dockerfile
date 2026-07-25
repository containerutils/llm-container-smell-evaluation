# syntax=docker/dockerfile:1

# -------- Build Stage --------
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app/

# Copy service source
COPY ./src/ad/ ./

# Copy proto definitions required for build
COPY ./pb ./pb

# Ensure gradlew is executable
RUN chmod +x ./gradlew

# Build the application
RUN ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

# -------- Runtime Stage --------
FROM --platform=linux/amd64 eclipse-temurin:21-jre AS release

WORKDIR /usr/src/app/

# Copy built distribution from builder stage
COPY --from=builder /usr/src/app/build/install/opentelemetry-demo-ad/ ./

# Environment variables required by the service
ENV OTEL_SERVICE_NAME=ad
ENV OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317
ENV AD_PORT=9099

EXPOSE 9099

ENTRYPOINT ["./bin/Ad"]
