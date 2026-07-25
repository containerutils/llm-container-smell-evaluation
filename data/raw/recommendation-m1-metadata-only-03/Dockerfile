FROM --platform=linux/amd64 python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:${PATH}" \
    OTEL_SERVICE_NAME=recommendation \
    RECOMMENDATION_PORT=8085

WORKDIR /app

RUN python -m venv /opt/venv

COPY src/recommendation/requirements.txt ./requirements.txt

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

COPY src/recommendation/ ./

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
