FROM --platform=linux/amd64 eclipse-temurin:21-jdk-jammy AS build

WORKDIR /workspace
COPY . .

WORKDIR /workspace/src/ad
RUN chmod +x ./gradlew \
    && if [ ! -e ./pb ] && [ -d /workspace/pb ]; then ln -s /workspace/pb ./pb; fi \
    && ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

FROM --platform=linux/amd64 eclipse-temurin:21-jre-jammy

WORKDIR /app

COPY --from=build /workspace/src/ad/build/install/opentelemetry-demo-ad/ /app/

ENV OTEL_SERVICE_NAME=ad \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    AD_PORT=9099

EXPOSE 9099

ENTRYPOINT ["./bin/Ad"]
