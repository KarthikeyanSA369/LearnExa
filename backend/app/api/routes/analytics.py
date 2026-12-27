from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.models import Book, LearningActivity, Quiz, QuizAttempt, User
from app.db.session import get_db

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/overview")
def analytics_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    books_count = (
        db.query(func.count(Book.id)).filter(Book.user_id == current_user.id).scalar() or 0
    )
    questions_asked = (
        db.query(func.count(LearningActivity.id))
        .filter(
            LearningActivity.user_id == current_user.id,
            LearningActivity.activity_type == "question",
        )
        .scalar()
        or 0
    )
    quizzes_completed = (
        db.query(func.count(QuizAttempt.id))
        .filter(QuizAttempt.user_id == current_user.id)
        .scalar()
        or 0
    )
    avg_quiz_score = (
        db.query(func.avg(QuizAttempt.percentage))
        .filter(QuizAttempt.user_id == current_user.id)
        .scalar()
    )

    subject_rows = (
        db.query(Book.subject, func.avg(QuizAttempt.percentage))
        .join(Quiz, Quiz.book_id == Book.id)
        .join(QuizAttempt, QuizAttempt.quiz_id == Quiz.id)
        .filter(QuizAttempt.user_id == current_user.id)
        .group_by(Book.subject)
        .all()
    )

    topic_rows = (
        db.query(LearningActivity.topic, func.count(LearningActivity.id))
        .filter(
            LearningActivity.user_id == current_user.id,
            LearningActivity.topic.isnot(None),
        )
        .group_by(LearningActivity.topic)
        .order_by(func.count(LearningActivity.id).desc())
        .limit(5)
        .all()
    )

    return {
        "books_uploaded": int(books_count),
        "questions_asked": int(questions_asked),
        "quizzes_completed": int(quizzes_completed),
        "average_quiz_score": round(float(avg_quiz_score), 1)
        if avg_quiz_score is not None
        else None,
        "subject_performance": [
            {"subject": subj, "average_score": round(float(avg), 1)}
            for subj, avg in subject_rows
        ],
        "frequent_topics": [
            {"topic": topic, "count": int(cnt)} for topic, cnt in topic_rows
        ],
    }
