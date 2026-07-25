FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PATH="/app/venv/bin:$PATH"

COPY requirements.txt .

RUN python -m venv venv && \
    pip install --no-cache-dir -r requirements.txt && \
    opentelemetry-bootstrap -a install

COPY . .

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
