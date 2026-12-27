from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.models import Conversation, LearningActivity, Message, User
from app.db.session import get_db
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConversationSummaryOut,
    FeedbackRequest,
    MessageOut,
    RenameConversationRequest,
)
from app.services.rag_service import ModelUnavailableError, rag_service

router = APIRouter(tags=["AI Tutor & Conversations"])


@router.post("/api/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv: Conversation | None = None
    if payload.conversation_id:
        conv = (
            db.query(Conversation)
            .filter(
                Conversation.id == payload.conversation_id,
                Conversation.user_id == current_user.id,
            )
            .first()
        )
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found.")
    else:
        conv = Conversation(
            user_id=current_user.id,
            book_id=None if payload.book_id in (None, "all") else payload.book_id,
            title=payload.question.strip()[:60],
        )
        db.add(conv)
        db.flush()

    history = [
        {"role": m.role, "content": m.content}
        for m in conv.messages
    ]

    try:
        answer_text, sources = rag_service.answer_question(
            db=db,
            user_id=current_user.id,
            question=payload.question.strip(),
            answer_mode=payload.answer_mode,
            book_id=payload.book_id,
            history=history,
        )
    except ModelUnavailableError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=payload.question.strip(),
        sources=[],
    )
    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=answer_text,
        answer_mode=payload.answer_mode,
        sources=sources,
    )
    db.add(user_msg)
    db.add(assistant_msg)
    db.add(
        LearningActivity(
            user_id=current_user.id,
            activity_type="question",
            book_id=None if payload.book_id in (None, "all") else payload.book_id,
            topic=payload.question.strip()[:120],
        )
    )
    db.commit()
    db.refresh(conv)
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return ChatResponse(
        conversation_id=conv.id,
        conversation_title=conv.title,
        user_message=MessageOut.model_validate(user_msg),
        assistant_message=MessageOut.model_validate(assistant_msg),
    )


@router.get("/api/conversations", response_model=List[ConversationSummaryOut])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convs = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    return [ConversationSummaryOut.model_validate(c) for c in convs]


@router.get("/api/conversations/{conversation_id}", response_model=ConversationSummaryOut)
def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return ConversationSummaryOut.model_validate(conv)


@router.patch("/api/conversations/{conversation_id}", response_model=ConversationSummaryOut)
def rename_conversation(
    conversation_id: str,
    payload: RenameConversationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    conv.title = payload.title.strip()
    db.commit()
    db.refresh(conv)
    return ConversationSummaryOut.model_validate(conv)


@router.delete("/api/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"message": "Conversation deleted."}


@router.patch("/api/messages/{message_id}/feedback", response_model=MessageOut)
def update_message_feedback(
    message_id: str,
    payload: FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    msg = (
        db.query(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .filter(Message.id == message_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found.")
    msg.feedback = payload.feedback
    db.commit()
    db.refresh(msg)
    return MessageOut.model_validate(msg)
