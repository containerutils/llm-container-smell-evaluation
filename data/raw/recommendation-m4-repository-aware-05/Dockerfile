FROM --platform=linux/amd64 python:3.12-slim-bookworm

WORKDIR /usr/src/app

COPY src/recommendation/requirements.txt ./requirements.txt

RUN python -m venv venv \
    && ./venv/bin/pip install --no-cache-dir --upgrade pip \
    && ./venv/bin/pip install --no-cache-dir -r requirements.txt \
    && ./venv/bin/opentelemetry-bootstrap -a install

COPY src/recommendation/ ./

ENV PATH="/usr/src/app/venv/bin:${PATH}" \
    RECOMMENDATION_PORT=8085

EXPOSE 8085

ENTRYPOINT ["opentelemetry-instrument", "python", "recommendation_server.py"]
