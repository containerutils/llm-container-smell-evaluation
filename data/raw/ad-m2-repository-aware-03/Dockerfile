# syntax=docker/dockerfile:1

########################
# Build stage
########################
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /app

# Copy the Ad service module (build.gradle, settings.gradle, gradlew, src, pb, etc.)
COPY src/ad/ ./

# Ensure gradlew is executable
RUN chmod +x ./gradlew

# Build the application using the Gradle wrapper, pointing protoc at the local pb dir
RUN ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

########################
# Runtime stage
########################
FROM --platform=linux/amd64 eclipse-temurin:21-jre AS runtime

WORKDIR /app

# Copy the built distribution (preserving the documented startup path)
COPY --from=builder /app/build ./build

# Required environment variables (defaults provided, override as needed)
ENV AD_PORT=9099
ENV OTEL_SERVICE_NAME=ad
ENV OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
