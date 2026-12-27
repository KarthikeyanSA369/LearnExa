# Stage 1: Build React + Vite Frontend
FROM node:22-slim AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python FastAPI + RAG Backend
FROM python:3.10-slim
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./backend/
COPY core/ ./core/
COPY services/ ./services/
COPY database/ ./database/
COPY assets/ ./assets/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN mkdir -p /app/storage/books /app/storage/indexes /app/logs

EXPOSE 7860
ENV PORT=7860
CMD ["uvicorn", "backend.server:app", "--host", "0.0.0.0", "--port", "7860"]
