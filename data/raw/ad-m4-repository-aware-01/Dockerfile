# syntax=docker/dockerfile:1

# -----------------------------------------------------------------------------
# Build stage: compile the Ad service with the Gradle wrapper and generate
# the installable distribution (including the custom `Ad` start script).
# -----------------------------------------------------------------------------
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app/

# Copy the Gradle wrapper and build scripts first so dependency resolution
# is cached in its own layer.
COPY src/ad/gradlew src/ad/settings.gradle src/ad/build.gradle ./
COPY src/ad/gradle ./gradle

RUN chmod +x ./gradlew \
    && ./gradlew downloadRepos --no-daemon

# Copy the full service sources and the protobuf definitions.
COPY src/ad/ ./
COPY pb/ ./pb/

# Documented build command.
RUN chmod +x ./gradlew \
    && ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

# -----------------------------------------------------------------------------
# Runtime stage: slim JRE image that runs the generated start script.
# -----------------------------------------------------------------------------
FROM --platform=linux/amd64 eclipse-temurin:21-jre

WORKDIR /usr/src/app/

COPY --from=builder /usr/src/app/build/install/opentelemetry-demo-ad ./build/install/opentelemetry-demo-ad

# The service requires AD_PORT; default it to the contracted port.
# OTEL_SERVICE_NAME and OTEL_EXPORTER_OTLP_ENDPOINT are supplied at runtime.
ENV AD_PORT=9099
EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
