# syntax=docker/dockerfile:1

# ---------- Build stage ----------
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /app

# Copy Gradle wrapper and dependency manifests first for layer caching
COPY src/ad/gradlew ./
COPY src/ad/gradle ./gradle
COPY src/ad/build.gradle src/ad/settings.gradle ./

# Copy the service source and the protobuf definitions
COPY src/ad/src ./src
COPY pb ./pb

# Build the installable distribution with the Gradle Wrapper
RUN chmod +x ./gradlew \
    && ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

# ---------- Runtime stage ----------
FROM --platform=linux/amd64 eclipse-temurin:21-jre

WORKDIR /app

# Copy only the built distribution from the builder stage
COPY --from=builder /app/build/install/opentelemetry-demo-ad ./build/install/opentelemetry-demo-ad

# Runtime configuration (OTEL_EXPORTER_OTLP_ENDPOINT / OTEL_SERVICE_NAME
# are supplied by the deployment environment)
ENV AD_PORT=9099 \
    OTEL_SERVICE_NAME=ad \
    JAVA_TOOL_OPTIONS="-XX:+UseContainerSupport"

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
