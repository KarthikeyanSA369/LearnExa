import json
import os
import tempfile
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from core.llm_engine import ModelUnavailableError
from core.rag_engine import stream_rag_answer
from database.db import get_session, init_db
from database.models import Conversation, LearningActivity, Message
from database.repository import Repository
from services import book_service, chat_service

WORKSPACE_USER_ID = "workspace-user"
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

init_db()

app = FastAPI(title="LearnExa API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:5175",
        "http://localhost:7860",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    book_id: str = Field(default="all")
    answer_mode: str = Field(default="Detailed Explanation")


class CreateConversationRequest(BaseModel):
    title: str = Field(default="New Chat", max_length=255)
    book_id: Optional[str] = None


@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": "LearnExa"}


# ---------------- BOOKS ENDPOINTS ----------------


@app.get("/api/books")
def list_books():
    return book_service.list_user_books(WORKSPACE_USER_ID)


@app.get("/api/books/{book_id}/status")
def get_book_status(book_id: str):
    books = book_service.list_user_books(WORKSPACE_USER_ID)
    match = next((b for b in books if b["id"] == book_id), None)
    if not match:
        raise HTTPException(status_code=404, detail="Book not found.")
    return match


@app.post("/api/books/upload", status_code=status.HTTP_201_CREATED)
async def upload_books(files: List[UploadFile] = File(...)):
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    results = []
    for f in files:
        orig_name = f.filename or "document.pdf"
        suffix = Path(orig_name).suffix
        content = await f.read()

        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        try:
            file_obj = {"path": tmp_path, "orig_name": orig_name}
            book_id, msg = book_service.enqueue_uploaded_book(WORKSPACE_USER_ID, file_obj)
            results.append(
                {
                    "filename": orig_name,
                    "book_id": book_id,
                    "accepted": bool(book_id),
                    "message": msg,
                }
            )
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    return {"uploads": results}


@app.post("/api/books/{book_id}/retry")
def retry_book(book_id: str):
    ok, msg = book_service.retry_failed_book(WORKSPACE_USER_ID, book_id)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg}


@app.delete("/api/books/{book_id}")
def delete_book(book_id: str):
    ok, msg = book_service.delete_user_book(WORKSPACE_USER_ID, book_id)
    if not ok:
        raise HTTPException(status_code=404, detail=msg)
    return {"message": msg}


# ---------------- CONVERSATIONS & STREAMING CHAT ----------------


@app.get("/api/conversations")
def list_conversations(search: str = ""):
    convs = chat_service.list_conversations(WORKSPACE_USER_ID, search=search)
    out = []
    for c in convs:
        msgs = chat_service.get_conversation_messages(WORKSPACE_USER_ID, c["id"])
        out.append({**c, "messages": msgs})
    return out


@app.post("/api/conversations", status_code=status.HTTP_201_CREATED)
def create_conversation(payload: CreateConversationRequest):
    with get_session() as db:
        conv = Conversation(
            user_id=WORKSPACE_USER_ID,
            book_id=None if payload.book_id in (None, "all") else payload.book_id,
            title=payload.title.strip() or "New Chat",
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return {
            "id": conv.id,
            "title": conv.title,
            "book_id": conv.book_id,
            "updated_at": conv.updated_at.strftime("%b %d, %H:%M"),
            "messages": [],
        }


@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: str):
    ok = chat_service.delete_conversation(WORKSPACE_USER_ID, conversation_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"message": "Conversation deleted."}


@app.post("/api/chat")
def chat_sync(payload: ChatRequest):
    gen = chat_service.stream_chat_turn(
        user_id=WORKSPACE_USER_ID,
        conv_id=payload.conversation_id,
        question=payload.question,
        book_id=payload.book_id,
        answer_mode=payload.answer_mode,
    )
    cid, final_text = list(gen)[-1]
    msgs = chat_service.get_conversation_messages(WORKSPACE_USER_ID, cid)
    last_assistant = next((m for m in reversed(msgs) if m["role"] == "assistant"), None)
    return {
        "conversation_id": cid,
        "content": final_text,
        "sources": last_assistant["sources"] if last_assistant else [],
    }


@app.post("/api/chat/stream")
def chat_stream(payload: ChatRequest):
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    def event_generator():
        with get_session() as db:
            repo = Repository(db)
            conv = (
                repo.get_conversation(WORKSPACE_USER_ID, payload.conversation_id)
                if payload.conversation_id
                else None
            )
            if not conv:
                conv = Conversation(
                    user_id=WORKSPACE_USER_ID,
                    book_id=None if payload.book_id == "all" else payload.book_id,
                    title=question[:60],
                )
                db.add(conv)
                db.flush()

            history = [
                {"role": m.role, "content": m.content}
                for m in repo.list_messages(conv.id)
            ]
            db.add(
                Message(
                    conversation_id=conv.id,
                    role="user",
                    content=question,
                    sources=[],
                )
            )
            db.add(
                LearningActivity(
                    user_id=WORKSPACE_USER_ID,
                    activity_type="question",
                    book_id=None if payload.book_id == "all" else payload.book_id,
                    topic=question[:120],
                )
            )
            db.commit()
            conv_id = conv.id

            yield f"data: {json.dumps({'type': 'meta', 'conversation_id': conv_id})}\n\n"

            try:
                token_stream, sources = stream_rag_answer(
                    db=db,
                    user_id=WORKSPACE_USER_ID,
                    question=question,
                    answer_mode=payload.answer_mode,
                    book_id=payload.book_id,
                    history=history,
                )
                final_answer = ""
                for partial in token_stream:
                    final_answer = partial
                    yield f"data: {json.dumps({'type': 'token', 'content': partial})}\n\n"

                db.add(
                    Message(
                        conversation_id=conv_id,
                        role="assistant",
                        content=final_answer,
                        answer_mode=payload.answer_mode,
                        sources=sources,
                    )
                )
                db.commit()
                yield f"data: {json.dumps({'type': 'done', 'conversation_id': conv_id, 'content': final_answer, 'sources': sources})}\n\n"
            except ModelUnavailableError as exc:
                err_msg = str(exc)
                yield f"data: {json.dumps({'type': 'error', 'detail': err_msg})}\n\n"
            except Exception as exc:
                yield f"data: {json.dumps({'type': 'error', 'detail': f'Chat generation failed: {exc}'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


# ---------------- SERVE BUILT REACT FRONTEND (PRODUCTION / DOCKER) ----------------
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
