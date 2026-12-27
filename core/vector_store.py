import os
from pathlib import Path
from threading import Lock
from typing import List, Tuple

import faiss
import numpy as np

from core.embeddings import embedding_service
from core.logger import get_logger

logger = get_logger("learnexa.vector_store")

VECTORSTORE_DIR = Path(__file__).resolve().parent.parent / "storage" / "indexes"
VECTORSTORE_DIR.mkdir(parents=True, exist_ok=True)


class VectorStore:
    def __init__(self) -> None:
        self._lock = Lock()

    def _index_path(self, user_id: str) -> Path:
        return VECTORSTORE_DIR / f"user_{user_id}.index"

    def _load_or_create(self, user_id: str, dim: int) -> faiss.IndexIDMap:
        path = self._index_path(user_id)
        if path.exists():
            return faiss.read_index(str(path))
        return faiss.IndexIDMap(faiss.IndexFlatIP(dim))

    def _atomic_write(self, index: faiss.Index, path: Path) -> None:
        tmp_path = path.with_suffix(".index.tmp")
        faiss.write_index(index, str(tmp_path))
        os.replace(tmp_path, path)

    def add_vectors(self, user_id: str, vector_ids: List[int], vectors: np.ndarray) -> None:
        if len(vector_ids) == 0 or vectors.shape[0] == 0:
            return
        dim = vectors.shape[1]
        with self._lock:
            path = self._index_path(user_id)
            index = self._load_or_create(user_id, dim)
            index.add_with_ids(vectors, np.array(vector_ids, dtype=np.int64))
            self._atomic_write(index, path)
            logger.info("Indexed %d vectors for user=%s (ntotal=%d)", len(vector_ids), user_id, index.ntotal)

    def add_chunks(self, user_id: str, vector_ids: List[int], texts: List[str]) -> None:
        if not texts:
            return
        vectors = embedding_service.embed(texts)
        self.add_vectors(user_id, vector_ids, vectors)

    def index_exists(self, user_id: str) -> bool:
        return self._index_path(user_id).exists()

    def remove_vectors(self, user_id: str, vector_ids: List[int]) -> None:
        path = self._index_path(user_id)
        if not path.exists() or not vector_ids:
            return
        with self._lock:
            index = faiss.read_index(str(path))
            index.remove_ids(np.array(vector_ids, dtype=np.int64))
            self._atomic_write(index, path)
            logger.info("Removed %d vectors for user=%s (ntotal=%d)", len(vector_ids), user_id, index.ntotal)

    def search(self, user_id: str, query: str, top_k: int = 5) -> List[Tuple[int, float]]:
        path = self._index_path(user_id)
        if not path.exists():
            return []
        q_vec = embedding_service.embed([query])
        with self._lock:
            index = faiss.read_index(str(path))
            if index.ntotal == 0:
                return []
            k = min(top_k, index.ntotal)
            scores, ids = index.search(q_vec, k)
        return [
            (int(vid), float(score))
            for vid, score in zip(ids[0], scores[0])
            if vid != -1
        ]


vector_store = VectorStore()
