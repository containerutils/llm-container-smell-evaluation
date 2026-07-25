# syntax=docker/dockerfile:1

# ---------- Build stage ----------
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app/

# Copy Gradle wrapper and dependency manifests first for better layer caching
COPY src/ad/gradlew* src/ad/settings.gradle* src/ad/build.gradle ./
COPY src/ad/gradle ./gradle

RUN chmod +x ./gradlew \
    && ./gradlew --no-daemon --version

# Copy the full service source and the protobuf definitions
COPY src/ad/ ./
COPY pb/ ./pb/

# Build the service distribution using the documented build command
RUN ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

# ---------- Runtime stage ----------
FROM --platform=linux/amd64 eclipse-temurin:21-jre

WORKDIR /usr/src/app/

COPY --from=builder /usr/src/app/build/install/opentelemetry-demo-ad ./build/install/opentelemetry-demo-ad

ENV OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    AD_PORT=9099

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
