# One image serves the API and the built web app, so a deployment has a single
# URL and no cross-origin rules to get wrong.
#
# Build from the repository root: docker build -t scholarflow .
# A host such as Railway picks this file up automatically.
FROM node:22-slim AS web

WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build


FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata

# libgl1 and libglib2.0-0 are what OpenCV needs at import time; without them
# cv2 fails with "libGL.so.1: cannot open shared object file".
# libgomp1 is OpenMP, used by the ONNX runtime and by OpenCV's parallel filters.
RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-eng \
        tesseract-ocr-hin \
        tesseract-ocr-pan \
        libgl1 \
        libglib2.0-0 \
        libgomp1 \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt ./
# This network drops connections mid-download; retries and a longer timeout turn
# a transient index failure into a slow build instead of a failed one.
ENV PIP_DEFAULT_TIMEOUT=60 \
    PIP_RETRIES=10
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY --from=web /web/dist ./web

RUN useradd --create-home --uid 10001 ocr \
    && mkdir -p /data/uploads /data/schemes /data/applications /data/accounts \
    && chown -R ocr:ocr /data /app

# Starts as root only to take ownership of a mounted data disk, then drops to
# the app user. See backend/entrypoint.sh.
COPY backend/entrypoint.sh /app/entrypoint.sh
RUN chmod 755 /app/entrypoint.sh

ENV PORT=8000
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT}/health/live" || exit 1

# A host such as Railway picks the port through $PORT.
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
