# syntax=docker/dockerfile:1
# AI-ИД: React/Vite собирается в первом этапе, FastAPI + Tesseract/EasyOCR
# работают во втором. Итоговый образ — один процесс на порту 8787.

FROM node:22-alpine AS frontend
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html vite.config.js ./
COPY public ./public
COPY src ./src
COPY scripts/harden-build.mjs ./scripts/harden-build.mjs
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOST=0.0.0.0 \
    PORT=8787 \
    EASYOCR_MODEL_DIR=/models/easyocr

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr tesseract-ocr-rus tesseract-ocr-eng \
        libgl1 libglib2.0-0 libgomp1 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./
# CPU-сборка torch: без CUDA, образ заметно меньше.
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu \
        torch==2.12.1+cpu torchvision==0.27.1+cpu \
    && pip install --no-cache-dir -r requirements.txt

COPY server ./server
COPY public/fonts ./public/fonts
COPY scripts/download_ocr_models.py ./scripts/download_ocr_models.py
RUN python scripts/download_ocr_models.py

COPY --from=frontend /app/dist ./dist

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/runtime /models \
    && chown -R appuser:appuser /app/runtime /models
USER appuser
EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/api/health', timeout=3)"

CMD ["python", "server/main.py"]
