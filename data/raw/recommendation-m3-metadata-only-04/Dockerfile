FROM python:3.12-slim

WORKDIR /usr/src/app

COPY requirements.txt ./

RUN pip install --no-cache-dir -r requirements.txt && \
    opentelemetry-bootstrap -a install

COPY . .

EXPOSE 8085

ENV RECOMMENDATION_PORT=8085

ENTRYPOINT ["opentelemetry-instrument", "python", "recommendation_server.py"]
