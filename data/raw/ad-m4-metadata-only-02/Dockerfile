# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS build
WORKDIR /build

COPY src/ad/ ./
COPY pb/ ./pb/

RUN chmod +x ./gradlew \
    && ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

FROM --platform=linux/amd64 eclipse-temurin:21-jre
WORKDIR /app

ENV AD_PORT=9099 \
    OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317

COPY --from=build /build/build/install/opentelemetry-demo-ad ./build/install/opentelemetry-demo-ad

EXPOSE 9099/tcp

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
