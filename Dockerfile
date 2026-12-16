# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Europe/Moscow

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY bot ./bot
COPY run.py ./
COPY docs/products.json ./docs/products.json

RUN useradd --create-home --uid 1000 bench \
    && mkdir -p /app/data \
    && chown -R bench:bench /app

USER bench

ENV DB_PATH=/app/data/shop.db

CMD ["python", "run.py"]
