---
title: LearnExa
sdk: docker
app_port: 7860
---

# LearnExa — AI Powered Learning Companion

Full-stack textbook-grounded AI learning platform built with **React + TypeScript + Vite + Tailwind CSS** (frontend), **FastAPI** (backend), **PyMuPDF**, **Sentence Transformers (`all-MiniLM-L6-v2`)**, **FAISS**, **SQLite**, and **GroqCloud (`openai/gpt-oss-20b`)**.

## Local Development

### 1. Backend (FastAPI)

```powershell
pip install -r requirements.txt
# Set GROQ_API_KEY in .env
uvicorn backend.server:app --reload --port 8000
```

### 2. Frontend (React + Vite)

```powershell
cd frontend
npm install
npm run dev
```

In production (or via Docker), `backend/server.py` serves the built `frontend/dist` SPA alongside `/api/*`.

## Hugging Face Docker Space Deployment

- Set `GROQ_API_KEY` in **Space Secrets** (never in client code or Git).
- `GROQ_MODEL` defaults to `openai/gpt-oss-20b` (subject to your Groq account's RPM/TPM limits).
- Enable **Persistent Storage** (or set `DATABASE_URL` to external PostgreSQL) to retain uploaded books, SQLite metadata, and FAISS indexes across Space restarts.
