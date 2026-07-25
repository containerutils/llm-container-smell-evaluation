# syntax=docker/dockerfile:1

# ---------- Build stage ----------
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app

# Copy Gradle wrapper and build configuration first for better layer caching
COPY gradlew settings.gradle build.gradle ./
COPY gradle/ gradle/

RUN chmod +x ./gradlew

# Pre-download dependencies (custom caching task defined in build.gradle)
RUN ./gradlew --no-daemon downloadRepos

# Copy protobuf definitions and application sources
COPY pb/ pb/
COPY src/ src/

# Build the installable distribution
RUN ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

# ---------- Runtime stage ----------
FROM --platform=linux/amd64 eclipse-temurin:21-jre

WORKDIR /usr/src/app

COPY --from=builder /usr/src/app/build/install/opentelemetry-demo-ad build/install/opentelemetry-demo-ad

# Runtime configuration. These are overridden by the orchestrator at runtime.
ENV AD_PORT=9099 \
    OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
