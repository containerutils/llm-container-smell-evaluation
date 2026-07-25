FROM --platform=linux/amd64 python:3.12-slim

WORKDIR /usr/src/app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY . .

RUN if [ -d "src/recommendation" ]; then \
        cp -r src/recommendation/* .; \
    fi

RUN python -m venv venv
ENV PATH="/usr/src/app/venv/bin:$PATH"

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    opentelemetry-bootstrap -a install

ENV RECOMMENDATION_PORT=8085
ENV OTEL_SERVICE_NAME=recommendationservice
ENV OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317
ENV PRODUCT_CATALOG_ADDR=productcatalogservice:3550

EXPOSE 8085

ENTRYPOINT ["opentelemetry-instrument", "python", "recommendation_server.py"]
