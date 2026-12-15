# Serverová časť – kontajner pre nasadenie (napr. Hetzner VPS).
# Build:  docker build -t robo-server server/
# Run:    docker run --env-file server/.env -p 8000:8000 -v robo-data:/app/data robo-server
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends libopus0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md ./
COPY robo_server ./robo_server
RUN pip install --no-cache-dir .

ENV ROBO_HOST=0.0.0.0 ROBO_PORT=8000 ROBO_DB_PATH=/app/data/robo.db ROBO_METRICS_PATH=/app/logs/turns.jsonl
EXPOSE 8000
CMD ["robo-server"]
