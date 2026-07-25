FROM python:3.12-slim

WORKDIR /usr/src/app

RUN python -m venv /venv
ENV PATH="/venv/bin:$PATH"

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && \
    opentelemetry-bootstrap -a install

COPY . .

ENV RECOMMENDATION_PORT=8085
EXPOSE 8085

CMD ["opentelemetry-instrument", "python", "recommendation_server.py"]
