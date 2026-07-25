# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

ARG SERVICE_DIR=src/ad

WORKDIR /usr/src/app

# Copy Gradle wrapper and build files first for better layer caching
COPY ${SERVICE_DIR}/gradlew ./gradlew
COPY ${SERVICE_DIR}/gradle ./gradle
COPY ${SERVICE_DIR}/build.gradle ./build.gradle
COPY ${SERVICE_DIR}/settings.gradle ./settings.gradle

RUN chmod +x ./gradlew

# Copy the rest of the service source
COPY ${SERVICE_DIR}/ ./

# Copy the proto definitions required for code generation
COPY pb ./pb

RUN ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

FROM --platform=linux/amd64 eclipse-temurin:21-jre AS release

WORKDIR /usr/src/app

COPY --from=builder /usr/src/app/build/install/opentelemetry-demo-ad/ ./

ENV OTEL_SERVICE_NAME=""
ENV OTEL_EXPORTER_OTLP_ENDPOINT=""
ENV AD_PORT=9099

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
