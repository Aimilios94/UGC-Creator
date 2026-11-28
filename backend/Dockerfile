# Two images from one file. Build from the repo root:
#   docker build -f backend/Dockerfile -t ugc-backend .                 # full: the worker, the local stack, CI
#   docker build -f backend/Dockerfile --target api -t ugc-api .        # slim: the Cloud Run API service
# The API never renders or composes in production, so it needs no ffmpeg: without it the image is
# less than half the size and the API wakes from zero faster (Cloud Run scales it to zero).

# --- api: Python, the dependencies and the app ---
FROM python:3.12-slim AS api

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8080

WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

COPY backend/app ./app
COPY backend/scripts ./scripts
COPY db/schema.sql /db/schema.sql

# Non-root; /data is the local-storage folder in Compose (Cloud Run uses GCS).
RUN useradd --uid 10001 --no-create-home app && mkdir -p /data && chown app /data
USER app

# API by default. The worker runs the full image with: python -m app.worker
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]

# --- full (default): the api stage plus ffmpeg (with libass for the burned-in captions) for
# compose.py and the output checks in the worker, and the mock clips on the local stack ---
FROM api AS full
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
USER app
