FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

ENV VIRTUAL_ENV=/app/venv
RUN python -m venv $VIRTUAL_ENV
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt && \
    opentelemetry-bootstrap -a install

COPY . .

ENV RECOMMENDATION_PORT=8085 \
    OTEL_SERVICE_NAME=recommendationservice \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    PRODUCT_CATALOG_ADDR=productcatalogservice:3550

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
