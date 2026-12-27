import json
import re
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.models import (
    Book,
    DocumentChunk,
    LearningActivity,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    User,
)
from app.db.session import get_db
from app.services.rag_service import ModelUnavailableError, rag_service

router = APIRouter(prefix="/api/quiz", tags=["AI Quiz"])


class GenerateQuizRequest(BaseModel):
    book_id: str
    chapter_filter: Optional[str] = None
    difficulty: str = Field(default="Intermediate")
    question_count: int = Field(default=3, ge=1, le=10)
    question_type: str = Field(default="MCQ")


class QuizQuestionOut(BaseModel):
    id: str
    question_type: str
    question_text: str
    options: List[str] = []
    reference_page: int

    model_config = {"from_attributes": True}


class QuizOut(BaseModel):
    id: str
    book_id: str
    difficulty: str
    question_type: str
    questions: List[QuizQuestionOut]


class SubmitQuizRequest(BaseModel):
    answers: Dict[str, str]


class QuestionResultOut(BaseModel):
    question_id: str
    question_text: str
    user_answer: str
    correct_answer: str
    is_correct: bool
    explanation: str
    reference_page: int


class QuizResultOut(BaseModel):
    attempt_id: str
    score_count: int
    total_count: int
    percentage: float
    results: List[QuestionResultOut]


@router.post("/generate", response_model=QuizOut, status_code=status.HTTP_201_CREATED)
def generate_quiz(
    payload: GenerateQuizRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    book = (
        db.query(Book)
        .filter(Book.id == payload.book_id, Book.user_id == current_user.id)
        .first()
    )
    if not book:
        raise HTTPException(status_code=404, detail="Selected book not found.")

    chunk_query = db.query(DocumentChunk).filter(
        DocumentChunk.book_id == book.id,
        DocumentChunk.user_id == current_user.id,
    )
    if payload.chapter_filter and payload.chapter_filter != "all":
        chunk_query = chunk_query.filter(
            DocumentChunk.chapter_title.ilike(f"%{payload.chapter_filter}%")
        )

    chunks = chunk_query.order_by(DocumentChunk.chunk_index.asc()).limit(6).all()
    if not chunks:
        raise HTTPException(
            status_code=400,
            detail="Insufficient textbook content available for this book/chapter to generate a quiz.",
        )

    context = "\n\n".join(
        f"[Page {c.page_number}] {c.content}" for c in chunks
    )

    system_prompt = (
        "You are an academic exam generator. Return ONLY a valid JSON array of objects. "
        "Each object must have keys: question_type, question_text, options (array of strings, empty for Short Answer), "
        "correct_answer, explanation, reference_page (integer)."
    )
    user_prompt = (
        f"Generate {payload.question_count} {payload.difficulty} level questions of type '{payload.question_type}' "
        f"using ONLY the textbook excerpts below:\n\n{context}"
    )

    try:
        raw_output = rag_service.generate_text(system_prompt, user_prompt, max_tokens=900)
    except ModelUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    match = re.search(r"\[.*\]", raw_output, re.DOTALL)
    if not match:
        raise HTTPException(
            status_code=502,
            detail="AI model did not return structured quiz JSON.",
        )

    try:
        parsed = json.loads(match.group(0))
        if not isinstance(parsed, list) or len(parsed) == 0:
            raise ValueError("Empty question list")
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to parse generated quiz JSON: {exc}",
        ) from exc

    quiz = Quiz(
        user_id=current_user.id,
        book_id=book.id,
        chapter_filter=payload.chapter_filter,
        difficulty=payload.difficulty,
        question_type=payload.question_type,
    )
    db.add(quiz)
    db.flush()

    created_questions: List[QuizQuestion] = []
    for item in parsed[: payload.question_count]:
        q = QuizQuestion(
            quiz_id=quiz.id,
            question_type=str(item.get("question_type") or payload.question_type),
            question_text=str(item.get("question_text") or "").strip(),
            options=list(item.get("options") or []),
            correct_answer=str(item.get("correct_answer") or "").strip(),
            explanation=str(item.get("explanation") or "").strip(),
            reference_page=int(item.get("reference_page") or chunks[0].page_number),
        )
        if q.question_text and q.correct_answer:
            db.add(q)
            created_questions.append(q)

    if not created_questions:
        db.rollback()
        raise HTTPException(
            status_code=502,
            detail="Generated quiz contained no valid questions.",
        )

    db.commit()
    db.refresh(quiz)
    return QuizOut(
        id=quiz.id,
        book_id=quiz.book_id,
        difficulty=quiz.difficulty,
        question_type=quiz.question_type,
        questions=[QuizQuestionOut.model_validate(q) for q in created_questions],
    )


@router.post("/{quiz_id}/submit", response_model=QuizResultOut)
def submit_quiz(
    quiz_id: str,
    payload: SubmitQuizRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    quiz = (
        db.query(Quiz)
        .filter(Quiz.id == quiz_id, Quiz.user_id == current_user.id)
        .first()
    )
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")

    questions = db.query(QuizQuestion).filter(QuizQuestion.quiz_id == quiz.id).all()
    if not questions:
        raise HTTPException(status_code=400, detail="Quiz has no questions.")

    correct_count = 0
    results: List[QuestionResultOut] = []
    for q in questions:
        user_ans = (payload.answers.get(q.id) or "").strip()
        is_correct = user_ans.lower() == q.correct_answer.strip().lower()
        if is_correct:
            correct_count += 1
        results.append(
            QuestionResultOut(
                question_id=q.id,
                question_text=q.question_text,
                user_answer=user_ans,
                correct_answer=q.correct_answer,
                is_correct=is_correct,
                explanation=q.explanation,
                reference_page=q.reference_page,
            )
        )

    total = len(questions)
    percentage = round((correct_count / total) * 100, 1)

    attempt = QuizAttempt(
        quiz_id=quiz.id,
        user_id=current_user.id,
        answers=payload.answers,
        score_count=correct_count,
        total_count=total,
        percentage=percentage,
    )
    db.add(attempt)
    db.add(
        LearningActivity(
            user_id=current_user.id,
            activity_type="quiz",
            book_id=quiz.book_id,
            topic=quiz.chapter_filter or "General Quiz",
            is_success=percentage >= 60.0,
        )
    )
    db.commit()
    db.refresh(attempt)

    return QuizResultOut(
        attempt_id=attempt.id,
        score_count=correct_count,
        total_count=total,
        percentage=percentage,
        results=results,
    )


@router.get("/history")
def quiz_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    attempts = (
        db.query(QuizAttempt, Quiz, Book)
        .join(Quiz, QuizAttempt.quiz_id == Quiz.id)
        .join(Book, Quiz.book_id == Book.id)
        .filter(QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.created_at.desc())
        .all()
    )
    return [
        {
            "attempt_id": a.id,
            "quiz_id": q.id,
            "book_title": b.title,
            "difficulty": q.difficulty,
            "score_count": a.score_count,
            "total_count": a.total_count,
            "percentage": a.percentage,
            "created_at": a.created_at,
        }
        for a, q, b in attempts
    ]
