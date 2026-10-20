FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY cerebro_api.py .
COPY knowledge_curator.py .
COPY frontend/ frontend/

EXPOSE 8000

ENV APP_ENV=production

RUN mkdir -p /app/vault_jarvis \
    && useradd --create-home --uid 10001 jarvis \
    && chown -R jarvis:jarvis /app
USER jarvis

CMD ["python", "cerebro_api.py"]