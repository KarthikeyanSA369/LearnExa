import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import fitz
import httpx
import pytest
from groq import RateLimitError

from core.llm_engine import GroqLLMEngine, ModelUnavailableError, llm_engine
from core.rag_engine import MODE_INSTRUCTIONS, build_rag_prompts
from database.db import Base, engine, init_db
from database.models import Book, DocumentChunk
from services import book_service, chat_service


@pytest.fixture(autouse=True)
def clean_env(tmp_path: Path, monkeypatch):
    Base.metadata.drop_all(bind=engine)
    init_db()
    monkeypatch.setattr(book_service, "UPLOAD_ROOT", tmp_path / "books")
    (tmp_path / "books").mkdir(parents=True, exist_ok=True)
    import core.vector_store as vs
    monkeypatch.setattr(vs, "VECTORSTORE_DIR", tmp_path / "indexes")
    (tmp_path / "indexes").mkdir(parents=True, exist_ok=True)
    yield


def test_missing_api_key_raises_clear_error(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    fresh = GroqLLMEngine()
    with pytest.raises(ModelUnavailableError, match="GROQ_API_KEY"):
        fresh.generate("System", "Hello")


def test_explanation_mode_and_rag_context_forwarding():
    book = Book(id="b1", title="Operating Systems", filename="os_notes.pdf")
    chunk = DocumentChunk(
        id="c1",
        book_id="b1",
        user_id="workspace-user",
        chunk_index=0,
        page_number=12,
        chapter_title="Chapter 1",
        content="Context switching saves the Process Control Block (PCB) into kernel memory.",
    )
    for mode in MODE_INSTRUCTIONS:
        sys_p, usr_p, sources = build_rag_prompts(
            [(chunk, book, 0.89)], "What is context switching?", mode
        )
        assert mode in sys_p
        assert "os_notes.pdf" in usr_p
        assert "Process Control Block" in usr_p
        assert sources[0]["book_title"] == "os_notes.pdf"
        assert sources[0]["page_number"] == 12


def test_rate_limit_error_handling(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_dummy_key")
    fresh = GroqLLMEngine()
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp = httpx.Response(429, request=req, headers={"Retry-After": "0"})
    rate_err = RateLimitError("Rate limit reached", response=resp, body=None)

    with patch.object(fresh, "_get_client") as mock_get_client:
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = rate_err
        mock_get_client.return_value = mock_client
        with pytest.raises(ModelUnavailableError, match="429"):
            fresh.generate("System", "Hello")


def test_real_groq_inference_and_full_rag_pipeline(tmp_path: Path):
    if not os.getenv("GROQ_API_KEY"):
        pytest.skip("BLOCKED: GROQ_API_KEY is not set.")

    # 1. Direct real chat completion
    direct_ans = llm_engine.generate(
        "You are LearnExa, an AI educational tutor.",
        "Explain what a data structure is in two concise sentences.",
        max_tokens=512,
    )
    assert isinstance(direct_ans, str)
    assert len(direct_ans.strip()) > 15

    # 2. Full PDF -> PyMuPDF -> Chunking -> Embedding -> FAISS -> Retrieval -> Groq -> Citation
    pdf_path = tmp_path / "os_chapter.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "Chapter 1: Processes\n"
        "A Process Control Block (PCB) stores the process state, program counter, "
        "and CPU registers during a context switch.",
    )
    doc.save(str(pdf_path))
    doc.close()

    ok, msg = book_service.process_uploaded_book("workspace-user", str(pdf_path))
    assert ok, msg

    gen = chat_service.stream_chat_turn(
        user_id="workspace-user",
        conv_id=None,
        question="What does a Process Control Block store during a context switch?",
        book_id="all",
        answer_mode="Simple Explanation",
    )
    cid, final_markdown = list(gen)[-1]
    assert cid is not None
    assert "AI Service Error" not in final_markdown
    assert "os_chapter.pdf" in final_markdown
    assert "Page 1" in final_markdown
