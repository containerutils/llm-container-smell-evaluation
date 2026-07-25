# syntax=docker/dockerfile:1.7

FROM --platform=$BUILDPLATFORM eclipse-temurin:21-jdk-jammy AS build

ARG OTEL_JAVAAGENT_VERSION=2.23.0

WORKDIR /workspace/src/ad

COPY src/ad/gradlew ./gradlew
COPY src/ad/gradle ./gradle
COPY src/ad/settings.gradle src/ad/build.gradle ./
COPY src/ad/pb ./pb

RUN chmod +x ./gradlew

RUN --mount=type=cache,target=/root/.gradle \
    ./gradlew downloadRepos --no-daemon -PprotoSourceDir=./pb

COPY src/ad/ ./

RUN --mount=type=cache,target=/root/.gradle \
    ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

ADD https://github.com/open-telemetry/opentelemetry-java-instrumentation/releases/download/v${OTEL_JAVAAGENT_VERSION}/opentelemetry-javaagent.jar /tmp/opentelemetry-javaagent.jar


FROM --platform=linux/amd64 eclipse-temurin:21-jre-jammy

WORKDIR /app

ENV AD_PORT=9099 \
    OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    OTEL_EXPORTER_OTLP_PROTOCOL=grpc \
    FLAGD_HOST=flagd \
    FLAGD_PORT=8013 \
    JAVA_TOOL_OPTIONS="-javaagent:/otel-javaagent.jar"

COPY --from=build /tmp/opentelemetry-javaagent.jar /otel-javaagent.jar
COPY --from=build /workspace/src/ad/build/install/opentelemetry-demo-ad ./build/install/opentelemetry-demo-ad

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
