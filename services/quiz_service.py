import json
import re
from typing import List, Optional, Tuple

from core.llm_engine import ModelUnavailableError, llm_engine
from database.db import get_session
from database.models import Book, DocumentChunk, LearningActivity, QuizAttempt

def generate_quiz_questions(
    user_id: str,
    book_id: str,
    chapter_filter: str,
    difficulty: str,
    question_count: int,
    question_type: str,
) -> Tuple[Optional[List[dict]], str]:
    with get_session() as db:
        book = (
            db.query(Book)
            .filter(Book.id == book_id, Book.user_id == user_id)
            .first()
        )
        if not book:
            return None, "Please select an uploaded book."

        q = db.query(DocumentChunk).filter(
            DocumentChunk.book_id == book.id,
            DocumentChunk.user_id == user_id,
        )
        if chapter_filter and chapter_filter != "All Chapters":
            q = q.filter(DocumentChunk.chapter_title.ilike(f"%{chapter_filter}%"))

        chunks = q.order_by(DocumentChunk.chunk_index.asc()).limit(6).all()
        if not chunks:
            return None, "Insufficient textbook content for this book/chapter to generate a quiz."

        context = "\n\n".join(f"[Page {c.page_number}] {c.content}" for c in chunks)

    system_prompt = (
        "Return ONLY a valid JSON array of question objects. "
        "Keys: question_text, options (array of strings, empty for Short Answer), "
        "correct_answer, explanation, reference_page (integer)."
    )
    user_prompt = (
        f"Generate {question_count} {difficulty} questions of type '{question_type}' "
        f"strictly from these textbook excerpts:\n\n{context}"
    )

    try:
        raw = llm_engine.generate(system_prompt, user_prompt, max_tokens=900)
    except ModelUnavailableError as exc:
        return None, f"Model unavailable: {exc}"

    match = re.search(r"\[.*\]", raw, re.DOTALL)
    if not match:
        return None, "Qwen2.5 did not return valid JSON quiz questions."

    try:
        parsed = json.loads(match.group(0))
        if not isinstance(parsed, list) or not parsed:
            raise ValueError("Empty list")
        return parsed[:question_count], f"Generated {min(len(parsed), question_count)} questions from {book.title}."
    except Exception as exc:
        return None, f"Failed to parse generated quiz JSON: {exc}"


def evaluate_and_save_quiz(
    user_id: str,
    book_id: str,
    book_title: str,
    difficulty: str,
    questions: List[dict],
    user_answers: List[str],
) -> str:
    correct = 0
    lines = []
    for idx, q in enumerate(questions):
        ans = (user_answers[idx] if idx < len(user_answers) else "").strip()
        truth = str(q.get("correct_answer", "")).strip()
        ok = ans.lower() == truth.lower() and bool(truth)
        if ok:
            correct += 1
        status_icon = "✅" if ok else "❌"
        lines.append(
            f"**{idx + 1}. {q.get('question_text', '')}** {status_icon}\n"
            f"- Your Answer: `{ans or '—'}`\n"
            f"- Correct Answer: `{truth}`\n"
            f"- Explanation (Page {q.get('reference_page', '?')}): {q.get('explanation', '')}"
        )

    total = max(len(questions), 1)
    pct = round((correct / total) * 100, 1)

    with get_session() as db:
        db.add(
            QuizAttempt(
                user_id=user_id,
                book_id=book_id,
                book_title=book_title,
                difficulty=difficulty,
                score_count=correct,
                total_count=len(questions),
                percentage=pct,
            )
        )
        db.add(
            LearningActivity(
                user_id=user_id,
                activity_type="quiz",
                book_id=book_id,
                topic=book_title,
                is_success=pct >= 60.0,
            )
        )
        db.commit()

    header = f"### Quiz Score: {correct} / {len(questions)} ({pct}%)\n\n"
    return header + "\n\n".join(lines)
