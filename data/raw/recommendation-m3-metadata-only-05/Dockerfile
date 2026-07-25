FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt && \
    opentelemetry-bootstrap -a install

COPY . .

ENV RECOMMENDATION_PORT=8085

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
