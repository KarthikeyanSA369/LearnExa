from pathlib import Path
from unittest.mock import patch

import fitz
import pytest

from core.embeddings import embedding_service
from core.llm_engine import ModelUnavailableError
from core.pdf_processor import DocumentProcessingError, extract_pdf
from core.rag_engine import retrieve_chunks
from core.text_chunker import chunk_pages
from database.db import Base, engine, get_session, init_db
from database.models import Book, User
from services import book_service, chat_service


@pytest.fixture(autouse=True)
def fresh_env(tmp_path: Path, monkeypatch):
    Base.metadata.drop_all(bind=engine)
    init_db()
    monkeypatch.setattr(book_service, "UPLOAD_ROOT", tmp_path / "books")
    (tmp_path / "books").mkdir(parents=True, exist_ok=True)
    import core.vector_store as vs
    monkeypatch.setattr(vs, "VECTORSTORE_DIR", tmp_path / "indexes")
    (tmp_path / "indexes").mkdir(parents=True, exist_ok=True)
    yield


def _make_pdf(tmp_path: Path, filename: str, pages_text: list[str]) -> str:
    p = tmp_path / filename
    doc = fitz.open()
    for txt in pages_text:
        page = doc.new_page()
        page.insert_text((72, 72), txt)
    doc.save(str(p))
    doc.close()
    return str(p)


def test_pdf_extraction_page_preservation_and_chunking(tmp_path: Path):
    pdf_path = _make_pdf(
        tmp_path,
        "os_textbook.pdf",
        [
            "Chapter 1: Processes\nA process is a program in execution.",
            "Chapter 2: Scheduling\nRound Robin uses a fixed time quantum.",
        ],
    )
    extracted = extract_pdf(Path(pdf_path), "os_textbook")
    assert extracted.total_pages == 2
    assert extracted.pages[0].page_number == 1
    assert extracted.pages[1].page_number == 2

    chunks = chunk_pages(extracted.pages, chunk_size=120, overlap=20)
    assert len(chunks) >= 2
    assert chunks[0].page_number == 1
    assert any(c.page_number == 2 for c in chunks)


def test_real_embedding_dimensions_and_end_to_end_faiss_rag(tmp_path: Path):
    # Real all-MiniLM-L6-v2 embedding dimension check (384)
    vecs = embedding_service.embed(["Context switching overhead in operating systems"])
    assert vecs.shape == (1, 384)

    pdf1 = _make_pdf(
        tmp_path,
        "os.pdf",
        ["Context switching saves the Process Control Block (PCB) into kernel memory."],
    )
    pdf2 = _make_pdf(
        tmp_path,
        "bio.pdf",
        ["Photosynthesis converts light energy into chemical energy in chloroplasts."],
    )

    ok1, msg1 = book_service.process_uploaded_book("workspace-user", pdf1)
    ok2, msg2 = book_service.process_uploaded_book("workspace-user", pdf2)
    assert ok1, msg1
    assert ok2, msg2

    books = book_service.list_user_books("workspace-user")
    assert len(books) == 2
    assert all(b["status"] == "Ready" for b in books)

    os_book_id = next(b["id"] for b in books if "os" in b["filename"])

    # Retrieval scoped to OS book vs All Books
    with get_session() as db:
        hits_os = retrieve_chunks(
            db, "workspace-user", "What does context switching save?", book_id=os_book_id
        )
        assert len(hits_os) >= 1
        assert hits_os[0][1].id == os_book_id
        assert hits_os[0][0].page_number == 1

    # Delete OS book and verify FAISS cleanup
    del_ok, _ = book_service.delete_user_book("workspace-user", os_book_id)
    assert del_ok
    remaining = book_service.list_user_books("workspace-user")
    assert len(remaining) == 1


def test_failure_cases_and_status_recovery(tmp_path: Path):
    # 1. Unsupported extension
    bad_ext = tmp_path / "notes.exe"
    bad_ext.write_bytes(b"binary")
    ok, msg = book_service.process_uploaded_book("workspace-user", str(bad_ext))
    assert not ok
    assert "unsupported" in msg.lower()

    # 2. Corrupted PDF
    corrupt = tmp_path / "corrupt.pdf"
    corrupt.write_bytes(b"%PDF-1.4-corrupted-bytes")
    ok, msg = book_service.process_uploaded_book("workspace-user", str(corrupt))
    assert not ok

    # 3. Empty/Scanned PDF
    blank = tmp_path / "blank.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.save(str(blank))
    doc.close()
    ok, msg = book_service.process_uploaded_book("workspace-user", str(blank))
    assert not ok
    assert "scanned" in msg.lower()

    # 4. Duplicate upload detection
    valid = _make_pdf(tmp_path, "dup.pdf", ["Relational algebra and BCNF normalization."])
    ok1, _ = book_service.process_uploaded_book("workspace-user", valid)
    ok2, msg2 = book_service.process_uploaded_book("workspace-user", valid)
    assert ok1
    assert not ok2
    assert "duplicate" in msg2.lower()

    # 5. Startup recovery for interrupted jobs
    with get_session() as db:
        db.add(
            Book(
                user_id="workspace-user",
                title="Interrupted Book",
                filename="interrupted.pdf",
                file_hash="abc123",
                file_path="missing.pdf",
                file_format="PDF",
                status="Embedding",
            )
        )
        db.commit()
    init_db()
    books = book_service.list_user_books("workspace-user")
    interrupted = next(b for b in books if b["title"] == "Interrupted Book")
    assert interrupted["status"] == "Failed"
    assert "interrupted" in (interrupted["error_message"] or "").lower()


def test_model_unavailable_handled_gracefully(tmp_path: Path):
    valid = _make_pdf(tmp_path, "ml.pdf", ["Bayes theorem computes posterior probability."])
    ok, _ = book_service.process_uploaded_book("workspace-user", valid)
    assert ok

    with patch(
        "core.llm_engine.llm_engine.stream",
        side_effect=ModelUnavailableError("Groq authentication failed"),
    ):
        gen = chat_service.stream_chat_turn(
            "workspace-user", None, "What is Bayes theorem?", "all", "Simple Explanation"
        )
        cid, text = list(gen)[-1]
        assert cid is not None
        assert "AI Service Error" in text
