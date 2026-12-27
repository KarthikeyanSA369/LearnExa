import os
from threading import Lock
from typing import List, Optional, TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

EMBEDDING_MODEL_NAME = os.getenv(
    "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
)


class EmbeddingService:
    def __init__(self) -> None:
        self._model: Optional["SentenceTransformer"] = None
        self._lock = Lock()

    def _get_model(self) -> "SentenceTransformer":
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from pathlib import Path
                    from huggingface_hub import snapshot_download
                    from sentence_transformers import SentenceTransformer

                    local_path = Path(__file__).resolve().parent.parent / ".hf_models" / "all-MiniLM-L6-v2"
                    if EMBEDDING_MODEL_NAME == "sentence-transformers/all-MiniLM-L6-v2":
                        if not (local_path / "config_sentence_transformers.json").exists():
                            snapshot_download(EMBEDDING_MODEL_NAME, local_dir=str(local_path))
                        self._model = SentenceTransformer(str(local_path))
                    else:
                        self._model = SentenceTransformer(EMBEDDING_MODEL_NAME)
        return self._model

    def embed(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 384), dtype=np.float32)
        model = self._get_model()
        vectors = model.encode(
            texts,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return vectors.astype(np.float32)


embedding_service = EmbeddingService()
