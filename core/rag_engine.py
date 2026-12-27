from typing import Dict, Iterator, List, Optional, Tuple

from sqlalchemy.orm import Session

from core.llm_engine import llm_engine
from core.vector_store import vector_store
from database.models import Book, DocumentChunk

MODE_INSTRUCTIONS: Dict[str, str] = {
    "Simple Explanation": (
        "Use beginner-friendly language, short sentences, and practical everyday examples."
    ),
    "Detailed Explanation": (
        "Provide a thorough concept explanation, highlight important terminology, and give a step-by-step breakdown."
    ),
    "Exam Preparation": (
        "Structure the answer for exam preparation: start with a clear definition, list important points, "
        "provide a structured answer, and include relevant examples."
    ),
    "Tanglish Explanation": (
        "Explain using natural Tanglish (write Tamil using English letters only) while preserving important English technical terminology."
    ),
}

BASE_SYSTEM_PROMPT = (
    "You are LearnExa, an AI educational tutor. Answer the student's question using the provided textbook context. "
    "Explain concepts clearly and accurately. Never invent facts, book titles, page numbers or citations. "
    "If the retrieved context does not contain enough information, clearly explain that the uploaded textbooks do not provide sufficient evidence."
)


def retrieve_chunks(
    db: Session,
    user_id: str,
    query: str,
    book_id: Optional[str] = None,
    top_k: int = 4,
) -> List[Tuple[DocumentChunk, Book, float]]:
    search_k = top_k * 4 if (book_id and book_id != "all") else top_k
    hits = vector_store.search(user_id, query, top_k=search_k)
    if not hits:
        return []

    vid_scores = {vid: score for vid, score in hits}
    rows = (
        db.query(DocumentChunk, Book)
        .join(Book, DocumentChunk.book_id == Book.id)
        .filter(
            DocumentChunk.user_id == user_id,
            Book.status == "Ready",
            DocumentChunk.faiss_vector_id.in_(list(vid_scores.keys())),
        )
        .all()
    )

    filtered: List[Tuple[DocumentChunk, Book, float]] = []
    for chunk, book in rows:
        if book_id and book_id != "all" and book.id != book_id:
            continue
        filtered.append((chunk, book, vid_scores.get(chunk.faiss_vector_id, 0.0)))

    filtered.sort(key=lambda x: x[2], reverse=True)
    return filtered[:top_k]


def build_rag_prompts(
    retrieved: List[Tuple[DocumentChunk, Book, float]],
    question: str,
    answer_mode: str,
    history: Optional[List[dict]] = None,
) -> Tuple[str, str, List[dict]]:
    context_blocks: List[str] = []
    sources: List[dict] = []
    seen = set()

    for chunk, book, score in retrieved:
        chapter = chunk.chapter_title or "Section"
        filename = book.filename or book.title
        context_blocks.append(
            f"[Book: {filename} | {chapter} | Page {chunk.page_number}]\n{chunk.content}"
        )
        key = (book.id, filename, chunk.page_number)
        if key not in seen:
            seen.add(key)
            sources.append(
                {
                    "book_id": book.id,
                    "book_title": filename,
                    "chapter_title": chapter,
                    "page_number": chunk.page_number,
                    "excerpt": chunk.content[:180].replace("\n", " "),
                    "score": round(score, 4),
                }
            )

    mode_instr = MODE_INSTRUCTIONS.get(
        answer_mode, MODE_INSTRUCTIONS["Detailed Explanation"]
    )
    history_block = ""
    if history:
        history_block = "\n".join(
            f"{m['role'].capitalize()}: {m['content']}" for m in history[-4:]
        )

    system_prompt = f"{BASE_SYSTEM_PROMPT}\n\nExplanation Mode ({answer_mode}): {mode_instr}"
    user_prompt = (
        f"Textbook Context:\n{chr(10).join(context_blocks)}\n\n"
        + (f"Recent Conversation:\n{history_block}\n\n" if history_block else "")
        + f"Student Question: {question}"
    )
    return system_prompt, user_prompt, sources


def stream_rag_answer(
    db: Session,
    user_id: str,
    question: str,
    answer_mode: str,
    book_id: Optional[str] = None,
    history: Optional[List[dict]] = None,
) -> Tuple[Iterator[str], List[dict]]:
    retrieved = retrieve_chunks(db, user_id, question, book_id=book_id, top_k=4)
    if not retrieved:
        def _empty_iter() -> Iterator[str]:
            yield (
                "The uploaded material does not contain sufficient information to answer this question reliably. "
                "Please upload a textbook covering this topic or switch the book selector to 'All Books'."
            )
        return _empty_iter(), []

    sys_prompt, usr_prompt, sources = build_rag_prompts(
        retrieved, question, answer_mode, history
    )
    return llm_engine.stream(sys_prompt, usr_prompt), sources
