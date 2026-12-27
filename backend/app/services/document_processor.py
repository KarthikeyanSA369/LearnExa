import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import fitz  # PyMuPDF
from docx import Document as DocxDocument


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    chapter_title: Optional[str] = None


@dataclass
class ExtractedDocument:
    title: str
    author: str
    total_pages: int
    pages: List[ExtractedPage]
    chapters_meta: List[dict]


@dataclass
class TextChunk:
    chunk_index: int
    page_number: int
    chapter_title: Optional[str]
    content: str


class DocumentProcessingError(Exception):
    def __init__(self, message: str, status_label: str = "Failed"):
        super().__init__(message)
        self.status_label = status_label


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def clean_text(raw: str) -> str:
    text = raw.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _detect_chapter_heading(page_text: str) -> Optional[str]:
    for line in page_text.splitlines()[:8]:
        stripped = line.strip()
        if re.match(r"^(chapter|unit|section)\s+\d+[:.\-\s]*.*$", stripped, re.IGNORECASE):
            return stripped[:180]
    return None


def extract_pdf(file_path: Path, fallback_title: str) -> ExtractedDocument:
    try:
        doc = fitz.open(str(file_path))
    except Exception as exc:
        raise DocumentProcessingError(
            f"Unable to open PDF file (possibly corrupted): {exc}",
            status_label="Failed",
        ) from exc

    try:
        if doc.page_count == 0:
            raise DocumentProcessingError("The uploaded PDF has 0 pages.", status_label="Failed")

        meta = doc.metadata or {}
        raw_title = (meta.get("title") or "").strip()
        raw_author = (meta.get("author") or "").strip()

        pages: List[ExtractedPage] = []
        current_chapter: Optional[str] = None
        chapters_meta: List[dict] = []
        total_chars = 0

        for idx in range(doc.page_count):
            page = doc.load_page(idx)
            cleaned = clean_text(page.get_text("text") or "")
            total_chars += len(cleaned)
            heading = _detect_chapter_heading(cleaned)
            if heading:
                current_chapter = heading
                chapters_meta.append(
                    {
                        "number": len(chapters_meta) + 1,
                        "title": heading,
                        "start_page": idx + 1,
                    }
                )
            if cleaned:
                pages.append(
                    ExtractedPage(
                        page_number=idx + 1,
                        text=cleaned,
                        chapter_title=current_chapter,
                    )
                )

        if total_chars == 0:
            raise DocumentProcessingError(
                "No selectable text was found in this PDF. It appears to be a scanned/image-only PDF, and OCR is not enabled on this server.",
                status_label="Unsupported (Scanned PDF)",
            )

        if not chapters_meta:
            chapters_meta.append(
                {"number": 1, "title": "Full Document", "start_page": 1}
            )

        return ExtractedDocument(
            title=raw_title or fallback_title,
            author=raw_author or "Unknown",
            total_pages=doc.page_count,
            pages=pages,
            chapters_meta=chapters_meta,
        )
    finally:
        doc.close()


def extract_txt(file_path: Path, fallback_title: str) -> ExtractedDocument:
    try:
        raw_bytes = file_path.read_bytes()
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text = raw_bytes.decode("latin-1")
    except Exception as exc:
        raise DocumentProcessingError(f"Failed to read TXT file: {exc}") from exc

    cleaned = clean_text(text)
    if not cleaned:
        raise DocumentProcessingError("The uploaded TXT file is empty.")

    page_size = 2500
    pages: List[ExtractedPage] = []
    for i in range(0, len(cleaned), page_size):
        slice_text = cleaned[i : i + page_size].strip()
        if slice_text:
            pages.append(
                ExtractedPage(
                    page_number=(i // page_size) + 1,
                    text=slice_text,
                    chapter_title="Document Text",
                )
            )

    return ExtractedDocument(
        title=fallback_title,
        author="Unknown",
        total_pages=len(pages),
        pages=pages,
        chapters_meta=[{"number": 1, "title": "Document Text", "start_page": 1}],
    )


def extract_docx(file_path: Path, fallback_title: str) -> ExtractedDocument:
    try:
        doc = DocxDocument(str(file_path))
    except Exception as exc:
        raise DocumentProcessingError(f"Unable to parse DOCX file: {exc}") from exc

    paragraphs = [clean_text(p.text) for p in doc.paragraphs if clean_text(p.text)]
    if not paragraphs:
        raise DocumentProcessingError("The uploaded DOCX document contains no text.")

    props = doc.core_properties
    title = (props.title or "").strip() or fallback_title
    author = (props.author or "").strip() or "Unknown"

    combined = "\n\n".join(paragraphs)
    page_size = 2500
    pages: List[ExtractedPage] = []
    for i in range(0, len(combined), page_size):
        slice_text = combined[i : i + page_size].strip()
        if slice_text:
            pages.append(
                ExtractedPage(
                    page_number=(i // page_size) + 1,
                    text=slice_text,
                    chapter_title="Document Content",
                )
            )

    return ExtractedDocument(
        title=title,
        author=author,
        total_pages=len(pages),
        pages=pages,
        chapters_meta=[{"number": 1, "title": "Document Content", "start_page": 1}],
    )


def extract_document(file_path: Path, file_format: str, fallback_title: str) -> ExtractedDocument:
    fmt = file_format.upper()
    if fmt == "PDF":
        return extract_pdf(file_path, fallback_title)
    if fmt == "TXT":
        return extract_txt(file_path, fallback_title)
    if fmt == "DOCX":
        return extract_docx(file_path, fallback_title)
    raise DocumentProcessingError(f"Unsupported document format: {file_format}")


def chunk_pages(
    pages: List[ExtractedPage], chunk_size: int = 750, overlap: int = 120
) -> List[TextChunk]:
    chunks: List[TextChunk] = []
    idx = 0
    for page in pages:
        text = page.text
        if len(text) <= chunk_size:
            chunks.append(
                TextChunk(
                    chunk_index=idx,
                    page_number=page.page_number,
                    chapter_title=page.chapter_title,
                    content=text,
                )
            )
            idx += 1
            continue

        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            segment = text[start:end].strip()
            if segment:
                chunks.append(
                    TextChunk(
                        chunk_index=idx,
                        page_number=page.page_number,
                        chapter_title=page.chapter_title,
                        content=segment,
                    )
                )
                idx += 1
            if end >= len(text):
                break
            start = max(0, end - overlap)
    return chunks
