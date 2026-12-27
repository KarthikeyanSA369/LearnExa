from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.models import Bookmark, User
from app.db.session import get_db

router = APIRouter(prefix="/api/bookmarks", tags=["Bookmarks"])


class CreateBookmarkRequest(BaseModel):
    book_id: Optional[str] = None
    book_title: str = Field(..., min_length=1, max_length=255)
    chapter_title: str = Field(default="", max_length=255)
    page_number: int = Field(default=1, ge=1)
    note: str = Field(default="")
    highlighted_text: Optional[str] = None


class BookmarkResponse(BaseModel):
    id: str
    book_id: Optional[str] = None
    book_title: str
    chapter_title: str
    page_number: int
    note: str
    highlighted_text: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


@router.post("", response_model=BookmarkResponse, status_code=status.HTTP_201_CREATED)
def create_bookmark(
    payload: CreateBookmarkRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bm = Bookmark(
        user_id=current_user.id,
        book_id=payload.book_id,
        book_title=payload.book_title,
        chapter_title=payload.chapter_title,
        page_number=payload.page_number,
        note=payload.note,
        highlighted_text=payload.highlighted_text,
    )
    db.add(bm)
    db.commit()
    db.refresh(bm)
    return BookmarkResponse.model_validate(bm)


@router.get("", response_model=List[BookmarkResponse])
def list_bookmarks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = (
        db.query(Bookmark)
        .filter(Bookmark.user_id == current_user.id)
        .order_by(Bookmark.created_at.desc())
        .all()
    )
    return [BookmarkResponse.model_validate(b) for b in items]


@router.delete("/{bookmark_id}")
def delete_bookmark(
    bookmark_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bm = (
        db.query(Bookmark)
        .filter(Bookmark.id == bookmark_id, Bookmark.user_id == current_user.id)
        .first()
    )
    if not bm:
        raise HTTPException(status_code=404, detail="Bookmark not found.")
    db.delete(bm)
    db.commit()
    return {"message": "Bookmark deleted."}
