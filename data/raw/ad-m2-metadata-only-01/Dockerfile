# syntax=docker/dockerfile:1

##### Build stage #####
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app

# Copy the proto definitions required by the ad service build
COPY pb ./pb

# Copy the ad service source tree (includes gradlew, build.gradle, settings.gradle, src/...)
COPY src/ad ./ad

WORKDIR /usr/src/app/ad

RUN chmod +x ./gradlew

RUN ./gradlew installDist --no-daemon -PprotoSourceDir=../pb

##### Runtime stage #####
FROM --platform=linux/amd64 eclipse-temurin:21-jre AS runtime

WORKDIR /usr/src/app

COPY --from=builder /usr/src/app/ad/build/install/opentelemetry-demo-ad/ ./

ENV OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    AD_PORT=9099

EXPOSE 9099

ENTRYPOINT ["./bin/Ad"]
