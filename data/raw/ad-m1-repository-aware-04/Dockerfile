FROM eclipse-temurin:21-jdk-jammy AS builder

WORKDIR /workspace/src/ad

COPY src/ad/gradlew ./gradlew
COPY src/ad/gradle ./gradle
COPY src/ad/build.gradle src/ad/settings.gradle ./
COPY src/ad/pb ./pb

RUN chmod +x ./gradlew && ./gradlew downloadRepos --no-daemon

COPY src/ad/src ./src

RUN ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

FROM eclipse-temurin:21-jre-jammy

WORKDIR /app

ENV OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    AD_PORT=9099

COPY --from=builder /workspace/src/ad/build/install ./build/install

EXPOSE 9099

CMD ["./build/install/opentelemetry-demo-ad/bin/Ad"]
