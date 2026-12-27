import math
import shutil
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Dict, List, Optional, Tuple

import numpy as np

from core.embeddings import embedding_service
from core.logger import get_logger
from core.pdf_processor import DocumentProcessingError, compute_sha256, extract_document
from core.text_chunker import chunk_pages
from core.vector_store import vector_store
from database.db import get_session
from database.models import Book, DocumentChunk, LearningActivity
from database.repository import Repository

logger = get_logger("learnexa.book_service")

UPLOAD_ROOT = Path(__file__).resolve().parent.parent / "storage" / "books"
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
ALLOWED_EXT = {"pdf": "PDF", "txt": "TXT", "docx": "DOCX"}
MAX_FILE_BYTES = 50 * 1024 * 1024

PROCESSING_STAGES = [
    "Uploaded",
    "Queued",
    "Extracting Text",
    "Chunking",
    "Generating Embeddings",
    "Building FAISS Index",
    "Saving Metadata",
    "Ready",
]

_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="learnexa-ingest")
_ACTIVE_JOBS: Dict[str, Future] = {}
_JOBS_LOCK = Lock()


def _resolve_uploaded_file(file_item) -> Tuple[Optional[Path], str]:
    """Handle str, Path, or Gradio FileData objects cleanly across versions."""
    if file_item is None:
        return None, ""
    if isinstance(file_item, dict):
        raw_path = file_item.get("path") or file_item.get("name") or ""
        orig_name = file_item.get("orig_name") or Path(raw_path).name
    else:
        raw_path = getattr(file_item, "path", None) or getattr(file_item, "name", None) or str(file_item)
        orig_name = getattr(file_item, "orig_name", None) or Path(str(raw_path)).name
    if not raw_path:
        return None, ""
    return Path(str(raw_path)), str(orig_name)


def _update_job(
    book_id: str,
    stage: str,
    progress_detail: Optional[str] = None,
    progress_pct: Optional[int] = None,
    error_message: Optional[str] = None,
    preserve_stage: bool = False,
    **fields,
) -> None:
    with get_session() as db:
        book = db.query(Book).filter(Book.id == book_id).first()
        if not book:
            return
        book.status = stage
        if not preserve_stage:
            book.current_stage = stage
        if progress_detail is not None:
            book.progress_detail = progress_detail
        if progress_pct is not None:
            book.progress_pct = progress_pct
        book.error_message = error_message
        book.updated_at = datetime.now(timezone.utc)
        for k, v in fields.items():
            setattr(book, k, v)
        db.commit()


def run_book_processing_job(book_id: str) -> Tuple[bool, str]:
    """Executes all 8 stages with real progress and atomic persistence."""
    with get_session() as db:
        book = db.query(Book).filter(Book.id == book_id).first()
        if not book:
            return False, "Book record not found."
        user_id = book.user_id
        dest = Path(book.file_path)
        fmt = book.file_format
        fallback_title = book.title
        orig_filename = book.filename

    try:
        # Stage 3: Extracting Text
        logger.info("Extracting text for book_id=%s (%s)", book_id, orig_filename)
        _update_job(book_id, "Extracting Text", progress_detail="Reading document pages...", progress_pct=None)
        extracted = extract_document(dest, fmt, fallback_title)

        default_stem_title = Path(orig_filename).stem.replace("_", " ").replace("-", " ")
        resolved_title = extracted.title if fallback_title == default_stem_title else fallback_title

        # Stage 4: Chunking
        _update_job(
            book_id,
            "Chunking",
            progress_detail=f"Extracted {extracted.total_pages} pages; splitting into chunks...",
            progress_pct=None,
            title=resolved_title,
            author=extracted.author,
            total_pages=extracted.total_pages,
            chapters_meta=extracted.chapters_meta,
        )
        chunks = chunk_pages(extracted.pages)
        if not chunks:
            raise DocumentProcessingError("No readable text chunks could be extracted.")

        # Stage 5: Generating Embeddings (real batch progress)
        total_chunks = len(chunks)
        batch_size = 16
        total_batches = max(1, math.ceil(total_chunks / batch_size))
        _update_job(
            book_id,
            "Generating Embeddings",
            progress_detail=f"0 / {total_chunks} chunks",
            progress_pct=0,
        )

        all_vectors = []
        texts = [ch.content for ch in chunks]
        for b_idx in range(total_batches):
            start = b_idx * batch_size
            end = min(start + batch_size, total_chunks)
            batch_vecs = embedding_service.embed(texts[start:end])
            all_vectors.append(batch_vecs)
            pct = int(((b_idx + 1) / total_batches) * 100)
            _update_job(
                book_id,
                "Generating Embeddings",
                progress_detail=f"Batch {b_idx + 1}/{total_batches} ({end}/{total_chunks} chunks)",
                progress_pct=pct,
            )

        stacked_vectors = np.vstack(all_vectors)

        # Stage 6: Building FAISS Index
        _update_job(
            book_id,
            "Building FAISS Index",
            progress_detail=f"Adding {total_chunks} vectors to FAISS...",
            progress_pct=None,
        )
        with get_session() as db:
            repo = Repository(db)
            start_vid = repo.next_faiss_vector_id()
            vector_ids = [start_vid + i for i in range(total_chunks)]

            vector_store.add_vectors(user_id, vector_ids, stacked_vectors)
            if not vector_store.index_exists(user_id):
                raise RuntimeError("FAISS index file verification failed after write.")

            # Stage 7: Saving Metadata
            _update_job(
                book_id,
                "Saving Metadata",
                progress_detail=f"Persisting {total_chunks} chunk records...",
                progress_pct=None,
            )
            db.query(DocumentChunk).filter(DocumentChunk.book_id == book_id).delete()
            for i, ch in enumerate(chunks):
                db.add(
                    DocumentChunk(
                        book_id=book_id,
                        user_id=user_id,
                        chunk_index=ch.chunk_index,
                        page_number=ch.page_number,
                        chapter_title=ch.chapter_title,
                        content=ch.content,
                        faiss_vector_id=vector_ids[i],
                    )
                )
            db.add(
                LearningActivity(
                    user_id=user_id,
                    activity_type="upload",
                    book_id=book_id,
                    topic=resolved_title,
                )
            )
            db.commit()

        # Stage 8: Ready
        _update_job(
            book_id,
            "Ready",
            progress_detail=f"{extracted.total_pages} pages · {total_chunks} chunks indexed",
            progress_pct=100,
            error_message=None,
            completed_at=datetime.now(timezone.utc),
        )
        logger.info("Book Ready: book_id=%s chunks=%d", book_id, total_chunks)
        return True, f'Indexed "{resolved_title}" ({extracted.total_pages} pages, {total_chunks} chunks).'
    except DocumentProcessingError as exc:
        logger.warning("Document processing failed book_id=%s: %s", book_id, exc)
        _update_job(
            book_id,
            "Failed",
            progress_detail="Extraction failed",
            progress_pct=None,
            error_message=str(exc),
            preserve_stage=True,
        )
        return False, str(exc)
    except Exception as exc:
        logger.exception("Unexpected error processing book_id=%s", book_id)
        _update_job(
            book_id,
            "Failed",
            progress_detail="Processing failed",
            progress_pct=None,
            error_message=str(exc),
            preserve_stage=True,
        )
        return False, f"Processing failed: {exc}"
    finally:
        with _JOBS_LOCK:
            _ACTIVE_JOBS.pop(book_id, None)


def enqueue_uploaded_book(
    user_id: str,
    temp_file: object,
    custom_title: str = "",
    custom_author: str = "",
    subject: str = "General",
) -> Tuple[Optional[str], str]:
    """Validates, saves, marks Uploaded -> Queued, and starts background job."""
    src, orig_name = _resolve_uploaded_file(temp_file)
    if src is None or not src.exists():
        return None, "No file was received. Please select a valid PDF, TXT, or DOCX file."

    ext = (Path(orig_name).suffix or src.suffix).lstrip(".").lower()
    if ext not in ALLOWED_EXT:
        return None, f'Unsupported format "{ext or "unknown"}". Allowed: PDF, TXT, DOCX.'

    raw_bytes = src.read_bytes()
    if len(raw_bytes) == 0:
        return None, f'"{orig_name}" is empty (0 bytes).'
    if len(raw_bytes) > MAX_FILE_BYTES:
        return None, f'"{orig_name}" exceeds the 50 MB size limit.'

    file_hash = compute_sha256(raw_bytes)

    with get_session() as db:
        repo = Repository(db)
        dup = repo.get_book_by_hash(user_id, file_hash)
        if dup:
            return None, f'Duplicate file: "{dup.filename}" is already in your library ({dup.status}).'

        user_dir = UPLOAD_ROOT / user_id
        user_dir.mkdir(parents=True, exist_ok=True)
        dest = user_dir / f"{uuid.uuid4()}.{ext}"
        shutil.copy2(src, dest)

        job_id = str(uuid.uuid4())
        initial_title = custom_title.strip() or Path(orig_name).stem.replace("_", " ").replace("-", " ")
        book = Book(
            user_id=user_id,
            title=initial_title,
            author=custom_author.strip() or "Unknown",
            subject=subject.strip() or "General",
            filename=orig_name,
            file_hash=file_hash,
            file_path=str(dest),
            file_format=ALLOWED_EXT[ext],
            total_pages=0,
            status="Uploaded",
            job_id=job_id,
            current_stage="Uploaded",
            progress_detail="File received",
            progress_pct=None,
            chapters_meta=[],
        )
        db.add(book)
        db.commit()
        db.refresh(book)
        book_id = book.id

    _update_job(book_id, "Queued", progress_detail=f"Job {job_id[:8]} queued")

    with _JOBS_LOCK:
        if book_id not in _ACTIVE_JOBS:
            _ACTIVE_JOBS[book_id] = _EXECUTOR.submit(run_book_processing_job, book_id)

    return book_id, f'Queued "{orig_name}" (Job {job_id[:8]})'


def retry_failed_book(user_id: str, book_id: str) -> Tuple[bool, str]:
    with get_session() as db:
        book = Repository(db).get_book(user_id, book_id)
        if not book:
            return False, "Book not found."
        if book.status != "Failed":
            return False, f'Book "{book.filename}" is currently {book.status}.'
        if not Path(book.file_path).exists():
            return False, "Original file is no longer on disk; please re-upload."

        new_job_id = str(uuid.uuid4())
        book.job_id = new_job_id
        book.status = "Queued"
        book.current_stage = "Queued"
        book.progress_detail = f"Retry job {new_job_id[:8]} queued"
        book.progress_pct = None
        book.error_message = None
        db.commit()

    with _JOBS_LOCK:
        if book_id not in _ACTIVE_JOBS:
            _ACTIVE_JOBS[book_id] = _EXECUTOR.submit(run_book_processing_job, book_id)
    return True, f'Retrying "{book.filename}" (Job {new_job_id[:8]})'


def process_uploaded_book(
    user_id: str,
    temp_file: object,
    custom_title: str = "",
    custom_author: str = "",
    subject: str = "General",
) -> Tuple[bool, str]:
    """Synchronous upload + processing helper (used by tests)."""
    book_id, msg = enqueue_uploaded_book(
        user_id, temp_file, custom_title, custom_author, subject
    )
    if not book_id:
        return False, msg
    with _JOBS_LOCK:
        fut = _ACTIVE_JOBS.get(book_id)
    if fut is not None:
        return fut.result()
    return True, msg


def list_user_books(user_id: str) -> List[dict]:
    with get_session() as db:
        books = Repository(db).list_books(user_id)
        out = []
        for b in books:
            stage = b.current_stage or b.status
            if b.status == "Ready":
                completed = PROCESSING_STAGES[:-1]
            elif stage in PROCESSING_STAGES:
                idx = PROCESSING_STAGES.index(stage)
                completed = PROCESSING_STAGES[:idx]
            else:
                completed = []
            out.append(
                {
                    "id": b.id,
                    "job_id": b.job_id,
                    "title": b.title,
                    "filename": b.filename,
                    "author": b.author,
                    "subject": b.subject,
                    "file_format": b.file_format,
                    "total_pages": b.total_pages,
                    "status": b.status,
                    "current_stage": stage,
                    "completed_stages": completed,
                    "progress_detail": b.progress_detail,
                    "progress_pct": b.progress_pct,
                    "error_message": b.error_message,
                    "chapters_meta": b.chapters_meta or [],
                    "created_at": b.created_at.strftime("%Y-%m-%d"),
                    "updated_at": b.updated_at.strftime("%H:%M:%S") if b.updated_at else "",
                    "completed_at": b.completed_at.strftime("%H:%M:%S") if b.completed_at else "",
                }
            )
        return out


def delete_user_book(user_id: str, book_id: str) -> Tuple[bool, str]:
    with get_session() as db:
        repo = Repository(db)
        book = repo.get_book(user_id, book_id)
        if not book:
            return False, "Book not found."

        vids = [
            r[0]
            for r in db.query(DocumentChunk.faiss_vector_id)
            .filter(DocumentChunk.book_id == book.id, DocumentChunk.faiss_vector_id.isnot(None))
            .all()
        ]
        if vids:
            vector_store.remove_vectors(user_id, vids)

        Path(book.file_path).unlink(missing_ok=True)
        title = book.filename or book.title
        db.delete(book)
        db.commit()
        logger.info("Deleted book_id=%s (%s)", book_id, title)
        return True, f'Deleted "{title}".'
