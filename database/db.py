import os
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SQLITE_URL = f"sqlite:///{BASE_DIR / 'learnexa.db'}"
DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_SQLITE_URL)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def _ensure_book_columns() -> None:
    """Safely add new job-tracking columns to existing SQLite databases."""
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    if "books" not in insp.get_table_names():
        return
    existing = {col["name"] for col in insp.get_columns("books")}
    alters = {
        "job_id": "ALTER TABLE books ADD COLUMN job_id VARCHAR(36)",
        "current_stage": "ALTER TABLE books ADD COLUMN current_stage VARCHAR(64) DEFAULT 'Ready' NOT NULL",
        "progress_detail": "ALTER TABLE books ADD COLUMN progress_detail VARCHAR(255)",
        "progress_pct": "ALTER TABLE books ADD COLUMN progress_pct INTEGER",
        "updated_at": "ALTER TABLE books ADD COLUMN updated_at DATETIME",
        "completed_at": "ALTER TABLE books ADD COLUMN completed_at DATETIME",
    }
    with engine.begin() as conn:
        for col, ddl in alters.items():
            if col not in existing:
                conn.execute(text(ddl))


def init_db() -> None:
    from database import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _ensure_book_columns()
    with SessionLocal() as db:
        if not db.query(models.User).filter(models.User.id == "workspace-user").first():
            db.add(
                models.User(
                    id="workspace-user",
                    name="LearnExa Student",
                    email="workspace@learnexa.local",
                    hashed_password="single-page-workspace",
                )
            )
            db.commit()
        # Recover interrupted background jobs from a previous crash/restart
        in_progress = (
            "Uploaded",
            "Queued",
            "Extracting Text",
            "Chunking",
            "Generating Embeddings",
            "Building FAISS Index",
            "Saving Metadata",
            "Extracting",
            "Embedding",
            "Indexing",
        )
        stale_books = (
            db.query(models.Book)
            .filter(models.Book.status.in_(in_progress))
            .all()
        )
        for b in stale_books:
            b.status = "Failed"
            b.current_stage = "Failed"
            b.error_message = "Processing was interrupted by an application restart. Click Retry to reprocess."
        if stale_books:
            db.commit()


def get_session():
    return SessionLocal()
