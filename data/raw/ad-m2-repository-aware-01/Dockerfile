# syntax=docker/dockerfile:1

########################
# Build stage
########################
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app/ad

# Copy Gradle wrapper and build manifests first for better layer caching
COPY src/ad/gradlew ./gradlew
COPY src/ad/gradle ./gradle
COPY src/ad/build.gradle ./build.gradle
COPY src/ad/settings.gradle ./settings.gradle

RUN chmod +x ./gradlew

# Copy the rest of the ad service source, including its local pb directory
COPY src/ad/ ./

# Build the distributable using the Gradle wrapper, pointing protoSourceDir
# at the service-local pb directory as documented.
RUN ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

########################
# Runtime stage
########################
FROM --platform=linux/amd64 eclipse-temurin:21-jre AS release

WORKDIR /usr/src/app/ad

COPY --from=builder /usr/src/app/ad/build/install/opentelemetry-demo-ad/ ./build/install/opentelemetry-demo-ad/

ENV OTEL_SERVICE_NAME=ad
ENV OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317
ENV AD_PORT=9099

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
