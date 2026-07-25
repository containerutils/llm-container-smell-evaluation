FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /workspace
COPY . .

WORKDIR /workspace/src/ad
RUN chmod +x ./gradlew \
    && ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

FROM --platform=linux/amd64 eclipse-temurin:21-jre

WORKDIR /app

ENV OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    AD_PORT=9099

COPY --from=builder /workspace/src/ad/build/install/opentelemetry-demo-ad/ /app/

EXPOSE 9099

CMD ["/app/bin/Ad"]
