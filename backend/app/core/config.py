from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "LearnExa API"
    ENVIRONMENT: str = "development"
    SECRET_KEY: str = "dev-insecure-secret-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    DATABASE_URL: str = (
        "postgresql+psycopg2://learnexa:learnexa_dev_password@localhost:5432/learnexa"
    )

    UPLOAD_DIR: Path = Path("./storage/uploads")
    FAISS_DIR: Path = Path("./storage/faiss")
    MAX_UPLOAD_MB: int = 50

    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    LLM_MODEL: str = "Qwen/Qwen2.5-1.5B-Instruct"
    LLM_DEVICE: str = "auto"
    LLM_MAX_NEW_TOKENS: int = 512

    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:5175,http://localhost:3000"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
settings.FAISS_DIR.mkdir(parents=True, exist_ok=True)
