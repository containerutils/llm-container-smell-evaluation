# ---------- Build stage ----------
FROM --platform=linux/amd64 eclipse-temurin:21-jdk AS builder

WORKDIR /usr/src/app/

# Copy only the files needed to bootstrap the Gradle wrapper and resolve
# dependencies first, so these layers are cached across source changes.
COPY src/ad/gradlew src/ad/settings.gradle src/ad/build.gradle ./
COPY src/ad/gradle ./gradle

RUN chmod +x ./gradlew \
    && ./gradlew --no-daemon \
    && ./gradlew downloadRepos --no-daemon

# Copy the full service source along with the protobuf definitions.
COPY src/ad/ ./
COPY pb/ ./pb/

# Build the installable distribution:
#   build/install/opentelemetry-demo-ad/bin/Ad
RUN chmod +x ./gradlew \
    && ./gradlew installDist --no-daemon -PprotoSourceDir=./pb

# ---------- Runtime stage ----------
FROM --platform=linux/amd64 eclipse-temurin:21-jre

WORKDIR /usr/src/app/

COPY --from=builder /usr/src/app/build/install ./build/install

# The service requires AD_PORT and listens for gRPC on this port.
# OTEL_SERVICE_NAME and OTEL_EXPORTER_OTLP_ENDPOINT are provided at runtime.
ENV AD_PORT=9099

EXPOSE 9099

ENTRYPOINT ["./build/install/opentelemetry-demo-ad/bin/Ad"]
