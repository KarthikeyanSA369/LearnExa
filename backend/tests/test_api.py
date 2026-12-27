import io
from pathlib import Path
from unittest.mock import patch

import fitz
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.models import Base
from app.db.session import get_db
from app.main import app


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test.db"
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    settings.UPLOAD_DIR = tmp_path / "uploads"
    settings.FAISS_DIR = tmp_path / "faiss"
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    settings.FAISS_DIR.mkdir(parents=True, exist_ok=True)

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _create_sample_pdf(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_auth_register_login_and_isolation(client: TestClient):
    res = client.post(
        "/api/auth/register",
        json={
            "name": "Alice Student",
            "email": "alice@example.edu",
            "password": "StrongPassword123",
        },
    )
    assert res.status_code == 201
    token_a = res.json()["access_token"]

    login_res = client.post(
        "/api/auth/login",
        json={"email": "alice@example.edu", "password": "StrongPassword123"},
    )
    assert login_res.status_code == 200

    bad_login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.edu", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    me_res = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {token_a}"}
    )
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "alice@example.edu"


def test_pdf_upload_extraction_faiss_and_user_isolation(client: TestClient):
    u1 = client.post(
        "/api/auth/register",
        json={"name": "User One", "email": "u1@example.edu", "password": "Password123!"},
    ).json()["access_token"]
    u2 = client.post(
        "/api/auth/register",
        json={"name": "User Two", "email": "u2@example.edu", "password": "Password123!"},
    ).json()["access_token"]

    pdf_bytes = _create_sample_pdf(
        "Chapter 1: Operating Systems\nContext switching saves the Process Control Block."
    )

    with patch(
        "app.services.vector_store.vector_store.embed_texts",
        return_value=np.ones((1, 8), dtype=np.float32),
    ):
        upload_res = client.post(
            "/api/books/upload",
            headers={"Authorization": f"Bearer {u1}"},
            files={"file": ("os_notes.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
            data={"subject": "Computer Science"},
        )
    assert upload_res.status_code == 201
    book_id = upload_res.json()["id"]
    assert upload_res.json()["total_pages"] == 1

    # User 2 must not see User 1's book
    u2_books = client.get("/api/books", headers={"Authorization": f"Bearer {u2}"})
    assert u2_books.status_code == 200
    assert len(u2_books.json()) == 0

    u2_detail = client.get(
        f"/api/books/{book_id}", headers={"Authorization": f"Bearer {u2}"}
    )
    assert u2_detail.status_code == 404


def test_empty_pdf_rejected(client: TestClient):
    token = client.post(
        "/api/auth/register",
        json={"name": "Scanner Test", "email": "scan@example.edu", "password": "Password123!"},
    ).json()["access_token"]

    # PDF with 1 blank page (no selectable text)
    doc = fitz.open()
    doc.new_page()
    blank_pdf = doc.tobytes()
    doc.close()

    res = client.post(
        "/api/books/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("blank.pdf", io.BytesIO(blank_pdf), "application/pdf")},
    )
    assert res.status_code == 422
    assert "scanned" in res.json()["detail"].lower()


def test_bookmarks_and_analytics_empty_state(client: TestClient):
    token = client.post(
        "/api/auth/register",
        json={"name": "New User", "email": "new@example.edu", "password": "Password123!"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    analytics = client.get("/api/analytics/overview", headers=headers)
    assert analytics.status_code == 200
    assert analytics.json()["books_uploaded"] == 0
    assert analytics.json()["average_quiz_score"] is None

    bm = client.post(
        "/api/bookmarks",
        headers=headers,
        json={
            "book_title": "OS Concepts",
            "chapter_title": "Chapter 3",
            "page_number": 45,
            "note": "Key PCB diagram",
        },
    )
    assert bm.status_code == 201
    bm_id = bm.json()["id"]

    listed = client.get("/api/bookmarks", headers=headers)
    assert len(listed.json()) == 1

    deleted = client.delete(f"/api/bookmarks/{bm_id}", headers=headers)
    assert deleted.status_code == 200
