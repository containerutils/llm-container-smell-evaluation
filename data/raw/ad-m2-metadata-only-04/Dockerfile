# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS build

WORKDIR /usr/src/app

# Copy proto definitions used by the Ad service build
COPY pb ./pb

# Copy the Ad service source directory
COPY src/ad ./src/ad

WORKDIR /usr/src/app/src/ad

RUN chmod +x ./gradlew

RUN --mount=type=cache,target=/root/.gradle \
    ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

FROM --platform=linux/amd64 eclipse-temurin:21-jre AS release

WORKDIR /usr/src/app/

COPY --from=build /usr/src/app/src/ad/build/install/opentelemetry-demo-ad/ ./build/install/opentelemetry-demo-ad/

ENV OTEL_SERVICE_NAME=""
ENV OTEL_EXPORTER_OTLP_ENDPOINT=""
ENV AD_PORT=9099

EXPOSE ${AD_PORT}

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
