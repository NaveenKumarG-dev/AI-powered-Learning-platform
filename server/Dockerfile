FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_ENV=production

WORKDIR /app

# Runtime and build dependencies for mysqlclient + FFmpeg for audio/video merging
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        default-libmysqlclient-dev \
        pkg-config \
        ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY server/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY server /app/server
WORKDIR /app/server

RUN groupadd -r appgroup && useradd -r -g appgroup appuser \
    && mkdir -p /app/server/media /app/server/staticfiles \
    && chown -R appuser:appgroup /app/server

USER appuser

EXPOSE 8000

CMD ["gunicorn", "server.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "120"]
