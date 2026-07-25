# syntax=docker/dockerfile:1

########################
# Build stage
########################
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app

# Copy the whole build context so that Gradle wrapper, manifests,
# proto sources (./pb) and service sources are all available.
COPY . .

WORKDIR /usr/src/app/src/ad

# Ensure the wrapper is executable and build the distributable.
RUN chmod +x ./gradlew && \
    ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

########################
# Runtime stage
########################
FROM --platform=linux/amd64 eclipse-temurin:21-jre AS release

WORKDIR /usr/src/app/src/ad

# Copy only the installed distribution from the build stage.
COPY --from=builder /usr/src/app/src/ad/build/install/opentelemetry-demo-ad ./build/install/opentelemetry-demo-ad

# Required runtime configuration.
ENV OTEL_SERVICE_NAME="" \
    OTEL_EXPORTER_OTLP_ENDPOINT="" \
    AD_PORT=9099

EXPOSE ${AD_PORT}

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
