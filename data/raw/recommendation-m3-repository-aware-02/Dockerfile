FROM python:3.12-slim AS builder

WORKDIR /app

COPY . /tmp/build
RUN if [ -d "/tmp/build/src/recommendation" ]; then \
        cp -r /tmp/build/src/recommendation/* /app/; \
    else \
        cp -r /tmp/build/* /app/; \
    fi && \
    rm -rf /tmp/build

RUN python -m venv /app/venv
ENV PATH="/app/venv/bin:$PATH"

RUN pip install --no-cache-dir -r requirements.txt && \
    opentelemetry-bootstrap -a install

FROM python:3.12-slim AS runner

WORKDIR /app

COPY --from=builder /app /app

ENV PATH="/app/venv/bin:$PATH"
ENV RECOMMENDATION_PORT=8085

EXPOSE 8085

ENTRYPOINT ["opentelemetry-instrument", "python", "recommendation_server.py"]
