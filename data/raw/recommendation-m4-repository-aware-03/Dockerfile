FROM --platform=linux/amd64 python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /usr/src/app

COPY src/recommendation/requirements.txt ./requirements.txt

RUN python -m venv venv && \
    venv/bin/pip install --no-cache-dir -r requirements.txt && \
    venv/bin/opentelemetry-bootstrap -a install

COPY src/recommendation/ .

ENV PATH="/usr/src/app/venv/bin:$PATH"

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
