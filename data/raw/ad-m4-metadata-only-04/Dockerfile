# -----------------------------------------------------------------------------
# Build stage: compile the Ad gRPC service using the Gradle Wrapper
# -----------------------------------------------------------------------------
FROM eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app

# Copy the service sources (including the Gradle wrapper and build manifests)
COPY src/ad/ ./

# Copy the protobuf contract definitions referenced by -PprotoSourceDir=./pb
COPY pb/ ./pb/

# Build the installable distribution (build/install/opentelemetry-demo-ad)
RUN chmod +x ./gradlew \
    && ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

# -----------------------------------------------------------------------------
# Runtime stage: minimal Java 21 runtime for the installed distribution
# -----------------------------------------------------------------------------
FROM eclipse-temurin:21-jre

WORKDIR /usr/src/app

COPY --from=builder /usr/src/app/build/install/opentelemetry-demo-ad \
    ./build/install/opentelemetry-demo-ad

ENV OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    AD_PORT=9099

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
