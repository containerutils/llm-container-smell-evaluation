FROM --platform=linux/amd64 eclipse-temurin:21-jdk-jammy AS builder

WORKDIR /workspace/src/ad

COPY src/ad/ ./

RUN chmod +x ./gradlew \
    && ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

FROM --platform=linux/amd64 eclipse-temurin:21-jre-jammy

ENV OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    AD_PORT=9099 \
    FLAGD_HOST=flagd \
    FLAGD_PORT=8013

WORKDIR /app

COPY --from=builder /workspace/src/ad/build/install/opentelemetry-demo-ad/ ./

RUN groupadd --system app && useradd --system --gid app --home-dir /app app \
    && chown -R app:app /app

USER app

EXPOSE 9099

CMD ["./bin/Ad"]
