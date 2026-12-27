from pathlib import Path
from threading import Lock
from typing import List, Optional, Tuple

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

from app.core.config import settings


class VectorStoreService:
    """Manages SentenceTransformer embeddings and per-user FAISS indexes."""

    def __init__(self) -> None:
        self._model: Optional[SentenceTransformer] = None
        self._lock = Lock()

    def _get_model(self) -> SentenceTransformer:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    self._model = SentenceTransformer(settings.EMBEDDING_MODEL)
        return self._model

    def embed_texts(self, texts: List[str]) -> np.ndarray:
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

    def _index_path(self, user_id: str) -> Path:
        return settings.FAISS_DIR / f"user_{user_id}.index"

    def _load_or_create_index(self, user_id: str, dim: int) -> faiss.IndexIDMap:
        path = self._index_path(user_id)
        if path.exists():
            return faiss.read_index(str(path))
        base = faiss.IndexFlatIP(dim)
        return faiss.IndexIDMap(base)

    def add_chunks(
        self, user_id: str, vector_ids: List[int], texts: List[str]
    ) -> None:
        if not texts:
            return
        vectors = self.embed_texts(texts)
        dim = vectors.shape[1]
        with self._lock:
            index = self._load_or_create_index(user_id, dim)
            ids_arr = np.array(vector_ids, dtype=np.int64)
            index.add_with_ids(vectors, ids_arr)
            faiss.write_index(index, str(self._index_path(user_id)))

    def remove_vectors(self, user_id: str, vector_ids: List[int]) -> None:
        path = self._index_path(user_id)
        if not path.exists() or not vector_ids:
            return
        with self._lock:
            index = faiss.read_index(str(path))
            ids_arr = np.array(vector_ids, dtype=np.int64)
            index.remove_ids(ids_arr)
            faiss.write_index(index, str(path))

    def search(
        self, user_id: str, query: str, top_k: int = 5
    ) -> List[Tuple[int, float]]:
        path = self._index_path(user_id)
        if not path.exists():
            return []
        query_vec = self.embed_texts([query])
        with self._lock:
            index = faiss.read_index(str(path))
            if index.ntotal == 0:
                return []
            k = min(top_k, index.ntotal)
            scores, ids = index.search(query_vec, k)
        results: List[Tuple[int, float]] = []
        for vid, score in zip(ids[0], scores[0]):
            if vid != -1:
                results.append((int(vid), float(score)))
        return results


vector_store = VectorStoreService()
