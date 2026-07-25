FROM --platform=linux/amd64 eclipse-temurin:21-jdk-jammy AS builder

WORKDIR /workspace/src/ad

COPY src/ad/ ./

RUN chmod +x ./gradlew \
    && ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

FROM --platform=linux/amd64 eclipse-temurin:21-jre-jammy

WORKDIR /app

COPY --from=builder /workspace/src/ad/build/install/opentelemetry-demo-ad/ ./

ENV OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    AD_PORT=9099

EXPOSE 9099

CMD ["./bin/Ad"]
