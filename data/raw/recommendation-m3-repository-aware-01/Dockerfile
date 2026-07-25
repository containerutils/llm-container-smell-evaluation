FROM python:3.12-slim

WORKDIR /usr/src/app

RUN python -m venv venv
ENV PATH="/usr/src/app/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    opentelemetry-bootstrap -a install

COPY . .

ENV RECOMMENDATION_PORT=8085 \
    OTEL_SERVICE_NAME=recommendation \
    OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
    PRODUCT_CATALOG_ADDR=productcatalog:8080

EXPOSE 8085

ENTRYPOINT ["opentelemetry-instrument", "python", "recommendation_server.py"]
