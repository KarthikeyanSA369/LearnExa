import io
import time
from pathlib import Path

import fitz
import pytest
from fastapi.testclient import TestClient

from backend.server import app
from database.db import Base, engine, init_db
from services import book_service


@pytest.fixture(autouse=True)
def clean_env(tmp_path: Path, monkeypatch):
    Base.metadata.drop_all(bind=engine)
    init_db()
    monkeypatch.setattr(book_service, "UPLOAD_ROOT", tmp_path / "books")
    (tmp_path / "books").mkdir(parents=True, exist_ok=True)
    import core.vector_store as vs
    monkeypatch.setattr(vs, "VECTORSTORE_DIR", tmp_path / "indexes")
    (tmp_path / "indexes").mkdir(parents=True, exist_ok=True)
    yield


def _pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    pg = doc.new_page()
    pg.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def test_fastapi_health_upload_status_and_chat_stream():
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        pdf = _pdf_bytes(
            "Chapter 1: Processes\nA Process Control Block (PCB) stores process state and CPU registers."
        )
        up = client.post(
            "/api/books/upload",
            files=[("files", ("os_test.pdf", io.BytesIO(pdf), "application/pdf"))],
        )
        assert up.status_code == 201
        book_id = up.json()["uploads"][0]["book_id"]
        assert book_id is not None

        # Poll status until Ready
        deadline = time.time() + 45
        status_val = ""
        while time.time() < deadline:
            st = client.get(f"/api/books/{book_id}/status")
            assert st.status_code == 200
            status_val = st.json()["status"]
            if status_val in ("Ready", "Failed"):
                break
            time.sleep(0.25)
        assert status_val == "Ready"

        # Stream chat via /api/chat/stream
        with client.stream(
            "POST",
            "/api/chat/stream",
            json={
                "question": "What does a PCB store?",
                "book_id": book_id,
                "answer_mode": "Simple Explanation",
            },
        ) as resp:
            assert resp.status_code == 200
            body = "".join(resp.iter_text())
            assert '"type": "done"' in body
            assert "os_test.pdf" in body

        # Delete book
        del_res = client.delete(f"/api/books/{book_id}")
        assert del_res.status_code == 200
