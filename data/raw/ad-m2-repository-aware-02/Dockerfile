# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app/

COPY ./pb ./pb

WORKDIR /usr/src/app/src/ad

COPY ./src/ad/build.gradle ./src/ad/settings.gradle ./
COPY ./src/ad/gradle ./gradle
COPY ./src/ad/gradlew ./

RUN chmod +x ./gradlew

COPY ./src/ad/src ./src

RUN ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

FROM --platform=linux/amd64 eclipse-temurin:21-jre AS release

WORKDIR /usr/src/app/

COPY --from=builder /usr/src/app/src/ad/build/install/opentelemetry-demo-ad/ ./build/install/opentelemetry-demo-ad/

ENV OTEL_SERVICE_NAME="" \
    OTEL_EXPORTER_OTLP_ENDPOINT="" \
    AD_PORT=9099

EXPOSE ${AD_PORT}

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
