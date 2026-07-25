# syntax=docker/dockerfile:1

# -------- Build stage --------
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app/

# Copy the ad service directory (build.gradle, settings.gradle, gradlew, src, pb, etc.)
COPY ./src/ad/ ./

# Ensure the proto sources referenced by -PprotoSourceDir=./pb are present
COPY ./pb/ ./pb/

RUN chmod +x ./gradlew

RUN --mount=type=cache,target=/root/.gradle \
    ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

# -------- Runtime stage --------
FROM --platform=linux/amd64 eclipse-temurin:21-jre AS release

WORKDIR /usr/src/app/

COPY --from=builder /usr/src/app/build/install/opentelemetry-demo-ad/ ./

ENV OTEL_SERVICE_NAME="" \
    OTEL_EXPORTER_OTLP_ENDPOINT="" \
    AD_PORT=9099

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
