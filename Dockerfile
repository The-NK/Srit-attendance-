FROM python:3.12-slim

ARG INSTALL_LIBREOFFICE=false

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends fonts-liberation && \
    if [ "$INSTALL_LIBREOFFICE" = "true" ]; then \
      apt-get install -y --no-install-recommends libreoffice-writer libreoffice-impress poppler-utils fontconfig; \
    fi && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .
COPY index.html .
COPY portal/ ./portal/
COPY static/ ./static/
COPY data/SRIT_Template_Seed.json ./data/SRIT_Template_Seed.json

RUN mkdir -p /app/data/uploads /app/data/exports /app/data/assets

EXPOSE 8000

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --limit-concurrency 100 --timeout-keep-alive 5"]
