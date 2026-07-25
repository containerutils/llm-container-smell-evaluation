FROM --platform=linux/amd64 python:3.12-slim-bookworm AS builder

RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:${PATH}"

WORKDIR /build

COPY src/recommendation/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && opentelemetry-bootstrap -a install


FROM --platform=linux/amd64 python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:${PATH}" \
    RECOMMENDATION_PORT=8085 \
    OTEL_SERVICE_NAME=recommendation

WORKDIR /usr/src/app

COPY --from=builder /opt/venv /opt/venv
COPY src/recommendation/ .

RUN groupadd --system app \
    && useradd --system --gid app app \
    && chown -R app:app /usr/src/app
USER app

EXPOSE 8085

ENTRYPOINT ["opentelemetry-instrument", "python", "recommendation_server.py"]
