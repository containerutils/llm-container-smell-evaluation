# syntax=docker/dockerfile:1

###############################################################################
# Build stage: compile the Ad service and produce the install distribution
###############################################################################
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app

# Copy the Gradle wrapper and build descriptors first for better layer caching
COPY src/ad/gradlew* ./
COPY src/ad/gradle ./gradle
COPY src/ad/build.gradle src/ad/settings.gradle ./

# Make the wrapper executable and pre-fetch the Gradle distribution
RUN chmod +x ./gradlew && ./gradlew --no-daemon --version

# Copy the service sources and the protobuf definitions (protoSourceDir=./pb)
COPY src/ad/ ./
COPY pb/ ./pb/

# Documented build command
RUN chmod +x ./gradlew \
    && ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

###############################################################################
# Runtime stage: run the gRPC Ad service on a Java 21 JRE
###############################################################################
FROM --platform=linux/amd64 eclipse-temurin:21-jre

WORKDIR /usr/src/app

# Copy only the built distribution from the builder stage
COPY --from=builder /usr/src/app/build/install/opentelemetry-demo-ad ./build/install/opentelemetry-demo-ad

# Operational contract configuration (overridable at runtime)
ENV OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    AD_PORT=9099

EXPOSE 9099

# Documented startup command
ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
