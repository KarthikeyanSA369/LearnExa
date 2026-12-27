import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user
from app.db.models import Book, DocumentChunk, LearningActivity, User
from app.db.session import get_db
from app.schemas.books import BookDetailResponse, BookPageOut, BookResponse
from app.services.document_processor import (
    DocumentProcessingError,
    chunk_pages,
    compute_sha256,
    extract_document,
)
from app.services.vector_store import vector_store

router = APIRouter(prefix="/api/books", tags=["Books"])

ALLOWED_EXTENSIONS = {"pdf": "PDF", "txt": "TXT", "docx": "DOCX"}


@router.post("/upload", response_model=BookResponse, status_code=status.HTTP_201_CREATED)
async def upload_book(
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    author: Optional[str] = Form(default=None),
    subject: str = Form(default="General"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")

    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format. Allowed formats: PDF, TXT, DOCX.",
        )

    raw_bytes = await file.read()
    if len(raw_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
        )

    file_hash = compute_sha256(raw_bytes)
    duplicate = (
        db.query(Book)
        .filter(Book.user_id == current_user.id, Book.file_hash == file_hash)
        .first()
    )
    if duplicate:
        raise HTTPException(
            status_code=409,
            detail=f'This document is already in your library as "{duplicate.title}".',
        )

    user_dir = settings.UPLOAD_DIR / current_user.id
    user_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid.uuid4()}.{ext}"
    saved_path = user_dir / unique_name
    saved_path.write_bytes(raw_bytes)

    fallback_title = (
        title.strip()
        if title and title.strip()
        else Path(file.filename).stem.replace("_", " ").replace("-", " ")
    )
    file_format = ALLOWED_EXTENSIONS[ext]

    try:
        extracted = extract_document(saved_path, file_format, fallback_title)
        chunks = chunk_pages(extracted.pages)
        if not chunks:
            raise DocumentProcessingError("No readable text chunks could be extracted.")
    except DocumentProcessingError as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=500, detail=f"Document processing failed: {exc}"
        ) from exc

    final_title = title.strip() if title and title.strip() else extracted.title
    final_author = author.strip() if author and author.strip() else extracted.author

    book = Book(
        user_id=current_user.id,
        title=final_title,
        author=final_author,
        subject=subject.strip() or "General",
        filename=file.filename,
        file_hash=file_hash,
        file_path=str(saved_path),
        file_format=file_format,
        file_size_bytes=len(raw_bytes),
        total_pages=extracted.total_pages,
        status="Ready",
        chapters_meta=extracted.chapters_meta,
    )
    db.add(book)
    db.flush()

    max_vid = (
        db.query(func.coalesce(func.max(DocumentChunk.faiss_vector_id), 0)).scalar()
        or 0
    )
    vector_ids: List[int] = []
    chunk_texts: List[str] = []

    for i, ch in enumerate(chunks):
        vid = int(max_vid) + i + 1
        vector_ids.append(vid)
        chunk_texts.append(ch.content)
        db.add(
            DocumentChunk(
                book_id=book.id,
                user_id=current_user.id,
                chunk_index=ch.chunk_index,
                page_number=ch.page_number,
                chapter_title=ch.chapter_title,
                content=ch.content,
                faiss_vector_id=vid,
            )
        )

    try:
        vector_store.add_chunks(current_user.id, vector_ids, chunk_texts)
    except Exception as exc:
        db.rollback()
        saved_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to index document embeddings in FAISS: {exc}",
        ) from exc

    db.add(
        LearningActivity(
            user_id=current_user.id,
            activity_type="upload",
            book_id=book.id,
            topic=book.subject,
        )
    )
    db.commit()
    db.refresh(book)
    return BookResponse.model_validate(book)


@router.get("", response_model=List[BookResponse])
def list_books(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    books = (
        db.query(Book)
        .filter(Book.user_id == current_user.id)
        .order_by(Book.created_at.desc())
        .all()
    )
    return [BookResponse.model_validate(b) for b in books]


@router.get("/{book_id}", response_model=BookDetailResponse)
def get_book(
    book_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    book = (
        db.query(Book)
        .filter(Book.id == book_id, Book.user_id == current_user.id)
        .first()
    )
    if not book:
        raise HTTPException(status_code=404, detail="Book not found.")

    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.book_id == book.id, DocumentChunk.user_id == current_user.id)
        .order_by(DocumentChunk.page_number.asc(), DocumentChunk.chunk_index.asc())
        .all()
    )

    page_map: dict[int, BookPageOut] = {}
    for ch in chunks:
        if ch.page_number not in page_map:
            page_map[ch.page_number] = BookPageOut(
                page_number=ch.page_number,
                chapter_title=ch.chapter_title,
                content=ch.content,
            )
        else:
            page_map[ch.page_number].content += "\n\n" + ch.content

    base = BookResponse.model_validate(book).model_dump()
    return BookDetailResponse(**base, pages=list(page_map.values()))


@router.delete("/{book_id}")
def delete_book(
    book_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    book = (
        db.query(Book)
        .filter(Book.id == book_id, Book.user_id == current_user.id)
        .first()
    )
    if not book:
        raise HTTPException(status_code=404, detail="Book not found.")

    vector_ids = [
        row[0]
        for row in db.query(DocumentChunk.faiss_vector_id)
        .filter(
            DocumentChunk.book_id == book.id,
            DocumentChunk.faiss_vector_id.isnot(None),
        )
        .all()
    ]
    if vector_ids:
        vector_store.remove_vectors(current_user.id, vector_ids)

    Path(book.file_path).unlink(missing_ok=True)
    db.delete(book)
    db.commit()
    return {"message": "Book deleted successfully."}
