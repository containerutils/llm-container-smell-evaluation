# syntax=docker/dockerfile:1

# -----------------------------------------------------------------------------
# Build stage: compile the Ad service with the Gradle Wrapper on Java 21
# -----------------------------------------------------------------------------
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app

# Copy Gradle wrapper and build descriptors first so dependency resolution
# is cached in its own layer.
COPY src/ad/gradlew src/ad/settings.gradle src/ad/build.gradle ./
COPY src/ad/gradle ./gradle
RUN chmod +x ./gradlew \
    && ./gradlew downloadRepos --no-daemon

# Copy the full service sources. src/ad/pb contains demo.proto, which is
# wired in via -PprotoSourceDir=./pb.
COPY src/ad ./

# Documented build command
RUN chmod +x ./gradlew \
    && ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

# -----------------------------------------------------------------------------
# Runtime stage: Java 21 JRE running the installed distribution
# -----------------------------------------------------------------------------
FROM --platform=linux/amd64 eclipse-temurin:21-jre

WORKDIR /usr/src/app

# OpenTelemetry Java agent so OTEL_SERVICE_NAME / OTEL_EXPORTER_OTLP_ENDPOINT
# are honored and telemetry is exported to the otel-collector.
ARG OTEL_JAVA_AGENT_VERSION=2.23.0
ADD https://github.com/open-telemetry/opentelemetry-java-instrumentation/releases/download/v${OTEL_JAVA_AGENT_VERSION}/opentelemetry-javaagent.jar /otel/opentelemetry-javaagent.jar

# Installed distribution produced by `installDist`
COPY --from=builder /usr/src/app/build/install/opentelemetry-demo-ad ./build/install/opentelemetry-demo-ad

ENV AD_PORT=9099 \
    OTEL_SERVICE_NAME=ad \
    JAVA_TOOL_OPTIONS="-javaagent:/otel/opentelemetry-javaagent.jar"

# gRPC AdService (oteldemo.AdService/GetAds) listens on AD_PORT
EXPOSE 9099

# Documented startup command
ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
