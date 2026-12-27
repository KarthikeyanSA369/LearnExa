from typing import Iterator, List, Optional, Tuple

from core.llm_engine import ModelUnavailableError
from core.rag_engine import stream_rag_answer
from database.db import get_session
from database.models import Conversation, LearningActivity, Message
from database.repository import Repository


def list_conversations(user_id: str, search: str = "") -> List[dict]:
    with get_session() as db:
        convs = Repository(db).list_conversations(user_id, search=search)
        return [
            {
                "id": c.id,
                "title": c.title,
                "book_id": c.book_id,
                "updated_at": c.updated_at.strftime("%b %d, %H:%M"),
            }
            for c in convs
        ]


def get_conversation_messages(user_id: str, conv_id: str) -> List[dict]:
    with get_session() as db:
        repo = Repository(db)
        conv = repo.get_conversation(user_id, conv_id)
        if not conv:
            return []
        return [
            {
                "role": m.role,
                "content": m.content,
                "sources": m.sources or [],
                "answer_mode": m.answer_mode,
            }
            for m in repo.list_messages(conv.id)
        ]


def rename_conversation(user_id: str, conv_id: str, new_title: str) -> bool:
    if not new_title.strip():
        return False
    with get_session() as db:
        conv = Repository(db).get_conversation(user_id, conv_id)
        if not conv:
            return False
        conv.title = new_title.strip()[:255]
        db.commit()
        return True


def delete_conversation(user_id: str, conv_id: str) -> bool:
    with get_session() as db:
        conv = Repository(db).get_conversation(user_id, conv_id)
        if not conv:
            return False
        db.delete(conv)
        db.commit()
        return True


def format_sources_markdown(sources: List[dict]) -> str:
    if not sources:
        return ""
    import html as _html

    items = []
    for s in sources:
        title = _html.escape(str(s["book_title"]))
        page = int(s["page_number"])
        excerpt = _html.escape((s.get("excerpt") or "").strip())
        excerpt_html = (
            f"<details style='margin-top:4px;font-size:12px;color:#788276;'>"
            f"<summary style='cursor:pointer;color:#355E3B;font-weight:500;'>View source excerpt</summary>"
            f"<div style='margin-top:4px;padding:8px 10px;background:#F5F5DC;border-radius:10px;color:#243D28;line-height:1.5;'>{excerpt}...</div>"
            f"</details>"
            if excerpt
            else ""
        )
        items.append(
            f"<div style='margin-top:8px;padding:8px 12px;background:#FFFFFF;border:1px solid #DFE3D5;border-radius:12px;'>"
            f"<div style='font-size:13px;font-weight:600;color:#243D28;'>📕 {title}</div>"
            f"<div style='font-size:12px;color:#788276;margin-top:2px;'>Page {page}</div>"
            f"{excerpt_html}"
            f"</div>"
        )
    return (
        "\n\n<hr style='border:none;border-top:1px solid #DFE3D5;margin:16px 0 10px;'/>"
        "<div style='font-size:11px;font-weight:700;letter-spacing:0.06em;color:#788276;text-transform:uppercase;'>Sources</div>"
        + "".join(items)
    )


def stream_chat_turn(
    user_id: str,
    conv_id: Optional[str],
    question: str,
    book_id: str,
    answer_mode: str,
) -> Iterator[Tuple[str, str]]:
    """Yields (conversation_id, partial_assistant_markdown)."""
    question = question.strip()
    with get_session() as db:
        repo = Repository(db)
        if conv_id:
            conv = repo.get_conversation(user_id, conv_id)
            if not conv:
                conv = Conversation(
                    user_id=user_id,
                    book_id=None if book_id == "all" else book_id,
                    title=question[:60],
                )
                db.add(conv)
                db.flush()
        else:
            conv = Conversation(
                user_id=user_id,
                book_id=None if book_id == "all" else book_id,
                title=question[:60],
            )
            db.add(conv)
            db.flush()

        history = [
            {"role": m.role, "content": m.content}
            for m in repo.list_messages(conv.id)
        ]

        user_msg = Message(
            conversation_id=conv.id,
            role="user",
            content=question,
            sources=[],
        )
        db.add(user_msg)
        db.add(
            LearningActivity(
                user_id=user_id,
                activity_type="question",
                book_id=None if book_id == "all" else book_id,
                topic=question[:120],
            )
        )
        db.commit()
        active_conv_id = conv.id

        try:
            token_stream, sources = stream_rag_answer(
                db=db,
                user_id=user_id,
                question=question,
                answer_mode=answer_mode,
                book_id=book_id,
                history=history,
            )
            final_text = ""
            for partial in token_stream:
                final_text = partial
                yield active_conv_id, partial

            sources_md = format_sources_markdown(sources)
            full_saved = final_text + sources_md

            assistant_msg = Message(
                conversation_id=active_conv_id,
                role="assistant",
                content=full_saved,
                answer_mode=answer_mode,
                sources=sources,
            )
            db.add(assistant_msg)
            db.commit()
            yield active_conv_id, full_saved
        except ModelUnavailableError as exc:
            err_text = f"**AI Service Error:** {exc}"
            db.add(
                Message(
                    conversation_id=active_conv_id,
                    role="assistant",
                    content=err_text,
                    answer_mode=answer_mode,
                    sources=[],
                )
            )
            db.commit()
            yield active_conv_id, err_text
