FROM --platform=linux/amd64 python:3.12-slim

WORKDIR /app

COPY . /tmp/build/
RUN if [ -f "/tmp/build/src/recommendation/requirements.txt" ]; then \
        cp /tmp/build/src/recommendation/requirements.txt /app/ ; \
    elif [ -f "/tmp/build/requirements.txt" ]; then \
        cp /tmp/build/requirements.txt /app/ ; \
    fi && rm -rf /tmp/build

ENV VIRTUAL_ENV=/app/venv
RUN python -m venv $VIRTUAL_ENV
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

RUN pip install --no-cache-dir -r requirements.txt && \
    opentelemetry-bootstrap -a install

COPY . /tmp/build/
RUN if [ -d "/tmp/build/src/recommendation" ]; then \
        cp -r /tmp/build/src/recommendation/. /app/ ; \
    else \
        cp -r /tmp/build/. /app/ ; \
    fi && rm -rf /tmp/build

ENV RECOMMENDATION_PORT=8085

EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
