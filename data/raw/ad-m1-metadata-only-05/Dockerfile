FROM --platform=linux/amd64 eclipse-temurin:21-jdk-jammy AS builder

WORKDIR /workspace
COPY . .

WORKDIR /workspace/src/ad
RUN chmod +x ./gradlew && ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

FROM --platform=linux/amd64 eclipse-temurin:21-jre-jammy

WORKDIR /app/src/ad

ENV OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318 \
    AD_PORT=9099

COPY --from=builder /workspace/src/ad/build/install ./build/install

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
