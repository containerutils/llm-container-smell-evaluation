# syntax=docker/dockerfile:1

FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app/

# Copy gradle wrapper and build files first for better layer caching
COPY ./src/ad/gradlew ./gradlew
COPY ./src/ad/gradle ./gradle
COPY ./src/ad/build.gradle ./build.gradle
COPY ./src/ad/settings.gradle ./settings.gradle

RUN chmod +x ./gradlew
RUN ./gradlew downloadRepos --no-daemon || true

# Copy the rest of the service source, including the local pb directory
COPY ./src/ad/ ./

RUN chmod +x ./gradlew

RUN ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

FROM --platform=linux/amd64 eclipse-temurin:21-jre AS release

WORKDIR /usr/src/app/

COPY --from=builder /usr/src/app/build/install/opentelemetry-demo-ad/ ./build/install/opentelemetry-demo-ad/

ENV OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    AD_PORT=9099

EXPOSE ${AD_PORT}

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
