from dataclasses import dataclass
from typing import List, Optional

from core.pdf_processor import ExtractedPage


@dataclass
class TextChunk:
    chunk_index: int
    page_number: int
    chapter_title: Optional[str]
    content: str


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
