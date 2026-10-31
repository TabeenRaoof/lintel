# Lintel: the API, the built React front end, OCR and the rules, in one image.
# Models are NOT in the image: they run on an Ollama server (natively on the Mac, decision 2).

# --- 1. Build the React front end ---
FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- 2. The Python app ---
FROM python:3.12-slim

# Tesseract with English and orientation data; libglib for OpenCV.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app

# Dependencies first (cached unless pyproject/uv.lock change), then the code.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY alembic.ini ./
COPY migrations ./migrations
RUN uv sync --frozen --no-dev
COPY --from=frontend /frontend/dist ./frontend/dist

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

# Run as a non-root user.
RUN useradd --create-home lintel && mkdir -p /data/uploads && chown -R lintel /data /app
USER lintel

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && python -m lintel.app.seed && uvicorn lintel.app.main:create_app --factory --host 0.0.0.0 --port 8000"]
