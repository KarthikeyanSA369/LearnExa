from typing import List, Tuple

from database.db import get_session
from database.models import Bookmark
from database.repository import Repository


def add_bookmark(
    user_id: str,
    book_title: str,
    chapter_title: str,
    page_number: int,
    note: str,
) -> Tuple[bool, str]:
    if not book_title.strip():
        return False, "Book title is required."
    with get_session() as db:
        db.add(
            Bookmark(
                user_id=user_id,
                book_title=book_title.strip(),
                chapter_title=chapter_title.strip(),
                page_number=max(1, int(page_number)),
                note=note.strip(),
            )
        )
        db.commit()
    return True, "Bookmark saved."


def list_bookmarks(user_id: str) -> List[dict]:
    with get_session() as db:
        items = Repository(db).list_bookmarks(user_id)
        return [
            {
                "id": b.id,
                "book_title": b.book_title,
                "chapter_title": b.chapter_title,
                "page_number": b.page_number,
                "note": b.note,
                "created_at": b.created_at.strftime("%Y-%m-%d"),
            }
            for b in items
        ]


def delete_bookmark(user_id: str, bookmark_id: str) -> bool:
    with get_session() as db:
        bm = (
            db.query(Bookmark)
            .filter(Bookmark.id == bookmark_id, Bookmark.user_id == user_id)
            .first()
        )
        if not bm:
            return False
        db.delete(bm)
        db.commit()
        return True


def get_analytics_markdown(user_id: str) -> str:
    with get_session() as db:
        stats = Repository(db).get_analytics(user_id)

    if (
        stats["books_uploaded"] == 0
        and stats["questions_asked"] == 0
        and stats["quizzes_completed"] == 0
    ):
        return (
            "### No Learning Activity Yet\n\n"
            "Upload a textbook, ask questions in AI Tutor, or complete a quiz to see real analytics here."
        )

    avg_str = (
        f"{stats['average_quiz_score']}%"
        if stats["average_quiz_score"] is not None
        else "No quizzes completed yet"
    )
    lines = [
        "### Your Learning Analytics (Real Activity)",
        f"- **Books Uploaded:** {stats['books_uploaded']}",
        f"- **Questions Asked:** {stats['questions_asked']}",
        f"- **Quizzes Completed:** {stats['quizzes_completed']}",
        f"- **Average Quiz Score:** {avg_str}",
    ]
    if stats["recent_attempts"]:
        lines.append("\n#### Recent Quiz Attempts")
        for a in stats["recent_attempts"]:
            lines.append(
                f"- **{a.book_title}** ({a.difficulty}) — {a.score_count}/{a.total_count} ({a.percentage}%)"
            )
    return "\n".join(lines)
