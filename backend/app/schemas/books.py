from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class BookPageOut(BaseModel):
    page_number: int
    chapter_title: Optional[str] = None
    content: str


class BookResponse(BaseModel):
    id: str
    title: str
    author: str
    subject: str
    filename: str
    file_format: str
    file_size_bytes: int
    total_pages: int
    status: str
    error_message: Optional[str] = None
    chapters_meta: list
    created_at: datetime

    model_config = {"from_attributes": True}


class BookDetailResponse(BookResponse):
    pages: List[BookPageOut] = []
