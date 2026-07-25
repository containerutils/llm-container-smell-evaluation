FROM eclipse-temurin:21-jdk AS builder

WORKDIR /app

COPY . .

RUN if [ -d "src/ad" ]; then cp -r src/ad/* . && cp -r pb . 2>/dev/null || true; fi

RUN chmod +x gradlew

RUN ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

FROM eclipse-temurin:21-jre

WORKDIR /app

COPY --from=builder /app/build/install/opentelemetry-demo-ad ./build/install/opentelemetry-demo-ad

ENV AD_PORT=9099 \
    OTEL_SERVICE_NAME=adservice \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
