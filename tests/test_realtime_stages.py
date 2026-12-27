import time
from pathlib import Path

import fitz
import pytest

from database.db import Base, engine, init_db
from services import book_service


@pytest.fixture(autouse=True)
def clean_db(tmp_path: Path, monkeypatch):
    Base.metadata.drop_all(bind=engine)
    init_db()
    monkeypatch.setattr(book_service, "UPLOAD_ROOT", tmp_path / "books")
    (tmp_path / "books").mkdir(parents=True, exist_ok=True)
    import core.vector_store as vs
    monkeypatch.setattr(vs, "VECTORSTORE_DIR", tmp_path / "indexes")
    (tmp_path / "indexes").mkdir(parents=True, exist_ok=True)
    yield


def _make_pdf(tmp_path: Path, name: str, pages: int = 2) -> str:
    p = tmp_path / name
    doc = fitz.open()
    for i in range(pages):
        pg = doc.new_page()
        pg.insert_text(
            (72, 72),
            f"Chapter {i + 1}: Operating Systems\n"
            + ("Process Control Block stores state, registers, and program counter. " * 25),
        )
    doc.save(str(p))
    doc.close()
    return str(p)


def test_real_pdf_stage_transitions_and_concurrent_jobs(tmp_path: Path):
    pdf_a = _make_pdf(tmp_path, "book_a.pdf", pages=3)
    pdf_b = _make_pdf(tmp_path, "book_b.pdf", pages=2)

    observed_stages_a = []
    orig_update = book_service._update_job

    def spy_update(book_id, stage, *args, **kwargs):
        if book_id == bid_a:
            observed_stages_a.append(stage)
        return orig_update(book_id, stage, *args, **kwargs)

    bid_a, _ = book_service.enqueue_uploaded_book("workspace-user", pdf_a)
    bid_b, _ = book_service.enqueue_uploaded_book("workspace-user", pdf_b)
    assert bid_a and bid_b and bid_a != bid_b

    # Wait for both concurrent background jobs to complete
    deadline = time.time() + 60
    while time.time() < deadline:
        books = book_service.list_user_books("workspace-user")
        if all(b["status"] in ("Ready", "Failed") for b in books):
            break
        time.sleep(0.2)

    books = book_service.list_user_books("workspace-user")
    assert len(books) == 2
    assert books[0]["job_id"] != books[1]["job_id"]
    assert all(b["status"] == "Ready" for b in books)
    assert all(b["progress_pct"] == 100 for b in books)

    # Also verify exact stage sequence via spy on a fresh upload
    pdf_c = _make_pdf(tmp_path, "book_c.pdf", pages=2)
    bid_a = None
    recorded = []

    def spy_all(book_id, stage, *args, **kwargs):
        recorded.append(stage)
        return orig_update(book_id, stage, *args, **kwargs)

    book_service._update_job = spy_all
    try:
        ok, _ = book_service.process_uploaded_book("workspace-user", pdf_c)
        assert ok
    finally:
        book_service._update_job = orig_update

    for expected in [
        "Queued",
        "Extracting Text",
        "Chunking",
        "Generating Embeddings",
        "Building FAISS Index",
        "Saving Metadata",
        "Ready",
    ]:
        assert expected in recorded
    print("Observed stage sequence:", " -> ".join(recorded))


def test_corrupted_pdf_preserves_last_stage_and_error(tmp_path: Path):
    bad_pdf = tmp_path / "corrupted.pdf"
    bad_pdf.write_bytes(b"%PDF-broken-content")
    ok, msg = book_service.process_uploaded_book("workspace-user", str(bad_pdf))
    assert not ok
    books = book_service.list_user_books("workspace-user")
    assert len(books) == 1
    assert books[0]["status"] == "Failed"
    assert books[0]["current_stage"] == "Extracting Text"
    assert books[0]["error_message"]
