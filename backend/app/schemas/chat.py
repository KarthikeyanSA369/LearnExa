from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class SourceOut(BaseModel):
    book_id: str
    book_title: str
    chapter_title: str
    page_number: int
    score: Optional[float] = None


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    book_id: Optional[str] = None  # 'all' or specific book UUID
    answer_mode: str = Field(default="Detailed Explanation")


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    answer_mode: Optional[str] = None
    sources: List[SourceOut] = []
    feedback: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatResponse(BaseModel):
    conversation_id: str
    conversation_title: str
    user_message: MessageOut
    assistant_message: MessageOut


class ConversationSummaryOut(BaseModel):
    id: str
    book_id: Optional[str] = None
    title: str
    created_at: datetime
    updated_at: datetime
    messages: List[MessageOut] = []

    model_config = {"from_attributes": True}


class RenameConversationRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)


class FeedbackRequest(BaseModel):
    feedback: Optional[str] = Field(default=None, pattern="^(up|down)$")
