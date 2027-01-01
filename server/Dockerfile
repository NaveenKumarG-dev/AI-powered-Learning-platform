FROM node:20-alpine AS katex-assets
WORKDIR /tmp/katex
RUN npm init -y >/dev/null 2>&1 && npm install --no-save katex@0.19.8

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_ENV=production \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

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
RUN pip install --no-cache-dir -r /app/requirements.txt \
    && playwright install --with-deps chromium

# Offline KaTeX fonts/CSS/JS required by video_engine/renderer.py (_find_katex_dist checks parents[4])
COPY --from=katex-assets /tmp/katex/node_modules/katex/dist /app/frontend/node_modules/katex/dist

COPY server /app/server
WORKDIR /app/server

RUN groupadd -r appgroup && useradd -r -g appgroup appuser \
    && mkdir -p /app/server/media /app/server/staticfiles \
    && chown -R appuser:appgroup /app/server /ms-playwright

USER appuser

EXPOSE 8000

CMD ["gunicorn", "server.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "120"]
