FROM --platform=linux/amd64 python:3.12-slim

WORKDIR /usr/src/app

COPY src/recommendation/ ./

RUN pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install

ENV RECOMMENDATION_PORT=8085

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
