from threading import Lock
from typing import Dict, List, Optional, Tuple

import torch
from sqlalchemy.orm import Session
from transformers import AutoModelForCausalLM, AutoTokenizer

from app.core.config import settings
from app.db.models import Book, DocumentChunk
from app.services.vector_store import vector_store


class ModelUnavailableError(Exception):
    pass


MODE_INSTRUCTIONS: Dict[str, str] = {
    "Simple Explanation": (
        "Explain the concept in clear, everyday language suitable for a beginner. "
        "Use short paragraphs and a simple real-world analogy grounded in the textbook context."
    ),
    "Detailed Explanation": (
        "Provide a thorough, technically accurate academic explanation. "
        "Include clear headings, step-by-step reasoning, bullet points, and code/formulas if present in the context."
    ),
    "Exam Preparation": (
        "Format the answer for university exam preparation: start with a concise formal definition, "
        "list key points in numbered/bulleted form, highlight important exam takeaways, and note any trade-offs."
    ),
    "Tanglish Explanation": (
        "Explain the textbook concept in Tanglish (natural conversational Tamil written in English script mixed with standard English technical terms). "
        "Keep technical terms accurate while making the explanation friendly and easy to remember."
    ),
}


class QwenRAGService:
    def __init__(self) -> None:
        self._tokenizer = None
        self._model = None
        self._lock = Lock()

    def _load_model(self):
        if self._model is not None and self._tokenizer is not None:
            return self._tokenizer, self._model

        with self._lock:
            if self._model is not None and self._tokenizer is not None:
                return self._tokenizer, self._model
            try:
                dtype = torch.float16 if torch.cuda.is_available() else torch.float32
                device_map = "auto" if settings.LLM_DEVICE == "auto" else settings.LLM_DEVICE
                tokenizer = AutoTokenizer.from_pretrained(settings.LLM_MODEL)
                model = AutoModelForCausalLM.from_pretrained(
                    settings.LLM_MODEL,
                    torch_dtype=dtype,
                    device_map=device_map,
                    low_cpu_mem_usage=True,
                )
                model.eval()
                self._tokenizer = tokenizer
                self._model = model
            except Exception as exc:
                raise ModelUnavailableError(
                    f"Qwen2.5 model ({settings.LLM_MODEL}) could not be loaded: {exc}"
                ) from exc
        return self._tokenizer, self._model

    def generate_text(self, system_prompt: str, user_prompt: str, max_tokens: Optional[int] = None) -> str:
        tokenizer, model = self._load_model()
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        prompt_text = tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = tokenizer([prompt_text], return_tensors="pt").to(model.device)
        with torch.no_grad():
            outputs = model.generate(
                **inputs,
                max_new_tokens=max_tokens or settings.LLM_MAX_NEW_TOKENS,
                do_sample=True,
                temperature=0.35,
                top_p=0.9,
            )
        generated_ids = outputs[0][inputs.input_ids.shape[1] :]
        return tokenizer.decode(generated_ids, skip_special_tokens=True).strip()

    def retrieve_chunks(
        self,
        db: Session,
        user_id: str,
        query: str,
        book_id: Optional[str] = None,
        top_k: int = 5,
    ) -> List[Tuple[DocumentChunk, Book, float]]:
        # Fetch extra candidates when filtering to a single book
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
                DocumentChunk.faiss_vector_id.in_(list(vid_scores.keys())),
            )
            .all()
        )

        filtered: List[Tuple[DocumentChunk, Book, float]] = []
        for chunk, book in rows:
            if book_id and book_id != "all" and book.id != book_id:
                continue
            score = vid_scores.get(chunk.faiss_vector_id, 0.0)
            filtered.append((chunk, book, score))

        filtered.sort(key=lambda item: item[2], reverse=True)
        return filtered[:top_k]

    def answer_question(
        self,
        db: Session,
        user_id: str,
        question: str,
        answer_mode: str,
        book_id: Optional[str] = None,
        history: Optional[List[dict]] = None,
    ) -> Tuple[str, List[dict]]:
        retrieved = self.retrieve_chunks(db, user_id, question, book_id=book_id, top_k=4)
        if not retrieved:
            return (
                "I could not find relevant passages in your uploaded textbooks to answer this question. "
                "Please upload a textbook covering this topic or switch your book filter to 'All Uploaded Books'.",
                [],
            )

        context_blocks = []
        sources: List[dict] = []
        seen_sources = set()

        for chunk, book, score in retrieved:
            chapter = chunk.chapter_title or "Section"
            context_blocks.append(
                f"[Source: {book.title} | {chapter} | Page {chunk.page_number}]\n{chunk.content}"
            )
            key = (book.id, chapter, chunk.page_number)
            if key not in seen_sources:
                seen_sources.add(key)
                sources.append(
                    {
                        "book_id": book.id,
                        "book_title": book.title,
                        "chapter_title": chapter,
                        "page_number": chunk.page_number,
                        "score": round(score, 4),
                    }
                )

        mode_instruction = MODE_INSTRUCTIONS.get(
            answer_mode, MODE_INSTRUCTIONS["Detailed Explanation"]
        )
        history_text = ""
        if history:
            recent = history[-4:]
            history_text = "\n".join(
                f"{m['role'].capitalize()}: {m['content']}" for m in recent
            )

        system_prompt = (
            "You are LearnExa, an accurate textbook-grounded AI tutor. "
            "Answer ONLY using the provided textbook excerpts. "
            "If the excerpts do not contain enough information to answer, explicitly say so and do not invent facts or page numbers.\n\n"
            f"Explanation Style Instruction: {mode_instruction}"
        )

        user_prompt = (
            f"Textbook Context:\n{chr(10).join(context_blocks)}\n\n"
            + (f"Recent Conversation:\n{history_text}\n\n" if history_text else "")
            + f"Student Question: {question}"
        )

        answer = self.generate_text(system_prompt, user_prompt)
        return answer, sources


rag_service = QwenRAGService()
