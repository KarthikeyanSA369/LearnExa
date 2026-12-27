from typing import List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from database.models import (
    Book,
    Bookmark,
    Conversation,
    DocumentChunk,
    LearningActivity,
    Message,
    QuizAttempt,
    User,
)


class Repository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # Users
    def get_user_by_email(self, email: str) -> Optional[User]:
        return self.db.query(User).filter(User.email == email.lower()).first()

    def get_user_by_id(self, user_id: str) -> Optional[User]:
        return self.db.query(User).filter(User.id == user_id).first()

    # Books & Chunks
    def list_books(self, user_id: str) -> List[Book]:
        return (
            self.db.query(Book)
            .filter(Book.user_id == user_id)
            .order_by(Book.created_at.desc())
            .all()
        )

    def get_book(self, user_id: str, book_id: str) -> Optional[Book]:
        return (
            self.db.query(Book)
            .filter(Book.user_id == user_id, Book.id == book_id)
            .first()
        )

    def get_book_by_hash(self, user_id: str, file_hash: str) -> Optional[Book]:
        return (
            self.db.query(Book)
            .filter(Book.user_id == user_id, Book.file_hash == file_hash)
            .first()
        )

    def next_faiss_vector_id(self) -> int:
        val = self.db.query(func.coalesce(func.max(DocumentChunk.faiss_vector_id), 0)).scalar()
        return int(val or 0) + 1

    # Conversations & Messages
    def list_conversations(self, user_id: str, search: str = "") -> List[Conversation]:
        q = self.db.query(Conversation).filter(Conversation.user_id == user_id)
        if search.strip():
            q = q.filter(Conversation.title.ilike(f"%{search.strip()}%"))
        return q.order_by(Conversation.updated_at.desc()).all()

    def get_conversation(self, user_id: str, conv_id: str) -> Optional[Conversation]:
        return (
            self.db.query(Conversation)
            .filter(Conversation.user_id == user_id, Conversation.id == conv_id)
            .first()
        )

    def list_messages(self, conv_id: str) -> List[Message]:
        return (
            self.db.query(Message)
            .filter(Message.conversation_id == conv_id)
            .order_by(Message.created_at.asc())
            .all()
        )

    # Bookmarks
    def list_bookmarks(self, user_id: str) -> List[Bookmark]:
        return (
            self.db.query(Bookmark)
            .filter(Bookmark.user_id == user_id)
            .order_by(Bookmark.created_at.desc())
            .all()
        )

    # Analytics
    def get_analytics(self, user_id: str) -> dict:
        books_count = (
            self.db.query(func.count(Book.id)).filter(Book.user_id == user_id).scalar() or 0
        )
        questions_count = (
            self.db.query(func.count(LearningActivity.id))
            .filter(
                LearningActivity.user_id == user_id,
                LearningActivity.activity_type == "question",
            )
            .scalar()
            or 0
        )
        attempts = (
            self.db.query(QuizAttempt)
            .filter(QuizAttempt.user_id == user_id)
            .order_by(QuizAttempt.created_at.desc())
            .all()
        )
        avg_score = (
            round(sum(a.percentage for a in attempts) / len(attempts), 1)
            if attempts
            else None
        )
        return {
            "books_uploaded": int(books_count),
            "questions_asked": int(questions_count),
            "quizzes_completed": len(attempts),
            "average_quiz_score": avg_score,
            "recent_attempts": attempts[:10],
        }
