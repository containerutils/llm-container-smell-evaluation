FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /app

COPY . .

RUN chmod +x gradlew && ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

FROM --platform=linux/amd64 eclipse-temurin:21-jre

WORKDIR /app

COPY --from=builder /app/build/install/opentelemetry-demo-ad ./build/install/opentelemetry-demo-ad

ENV AD_PORT=9099 \
    OTEL_SERVICE_NAME=adservice \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
