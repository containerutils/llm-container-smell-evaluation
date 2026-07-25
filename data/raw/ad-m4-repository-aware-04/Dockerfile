# syntax=docker/dockerfile:1

# -----------------------------------------------------------------------------
# Build stage: compile the Ad service with the Gradle Wrapper (Java 21)
# -----------------------------------------------------------------------------
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app

# Copy the Gradle wrapper and build descriptors first to maximize layer caching
COPY src/ad/gradlew src/ad/settings.gradle src/ad/build.gradle ./
COPY src/ad/gradle ./gradle

# Make the wrapper executable and bootstrap the Gradle distribution
RUN chmod +x ./gradlew \
    && ./gradlew --no-daemon

# Pre-fetch dependencies (cached unless build.gradle changes)
RUN ./gradlew downloadRepos --no-daemon

# Copy the service sources and the protobuf definitions
COPY src/ad/src ./src
COPY pb ./pb

# Build the installable distribution
RUN ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

# -----------------------------------------------------------------------------
# Runtime stage: run the Ad gRPC service on a Java 21 JRE
# -----------------------------------------------------------------------------
FROM --platform=linux/amd64 eclipse-temurin:21-jre

WORKDIR /usr/src/app

COPY --from=builder /usr/src/app/build/install/opentelemetry-demo-ad ./build/install/opentelemetry-demo-ad

ENV AD_PORT=9099
ENV OTEL_SERVICE_NAME=ad

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
