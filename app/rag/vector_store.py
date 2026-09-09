from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

import chromadb

from ..config import get_settings
from .loaders import iter_supported_files, load_all
from .splitter import TextChunk, split_documents

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer


class VectorStore:
    collection_name = "cet_english_documents"

    def __init__(self) -> None:
        settings = get_settings()
        self.settings = settings
        self.client = chromadb.PersistentClient(path=str(settings.vector_store_dir))
        self.collection = self.client.get_or_create_collection(name=self.collection_name, metadata={"hnsw:space": "cosine"})
        self._model: SentenceTransformer | None = None
        self._lock = threading.RLock()
        self._is_indexing = False
        self.state_path = settings.vector_store_dir / "index_state.json"

    def _embedding_model(self) -> SentenceTransformer:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.settings.embedding_model)
        return self._model

    def _embed(self, texts: list[str]) -> list[list[float]]:
        return self._embedding_model().encode(texts, normalize_embeddings=True).tolist()

    def status(self) -> dict:
        state = {}
        if self.state_path.exists():
            try:
                state = json.loads(self.state_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                state = {}
        indexed_at = state.get("indexed_at")
        return {
            "document_count": len(iter_supported_files(self.settings.documents_dir)),
            "chunk_count": self.collection.count(),
            "indexed_at": datetime.fromisoformat(indexed_at) if indexed_at else None,
            "is_indexing": self._is_indexing,
            "message": state.get("message"),
        }

    def rebuild(self) -> dict:
        with self._lock:
            self._is_indexing = True
            try:
                documents = load_all(self.settings.documents_dir)
                chunks = split_documents(documents)
                existing = self.collection.get(include=[]).get("ids", [])
                if existing:
                    self.collection.delete(ids=existing)
                if chunks:
                    self.collection.add(
                        ids=[chunk.id for chunk in chunks],
                        embeddings=self._embed([chunk.text for chunk in chunks]),
                        documents=[chunk.text for chunk in chunks],
                        metadatas=[{"source": chunk.source, "page": chunk.page or 0} for chunk in chunks],
                    )
                state = {
                    "indexed_at": datetime.now(timezone.utc).isoformat(),
                    "message": "索引已更新" if chunks else "资料库为空，请先导入 PDF、Markdown 或 TXT 文件",
                }
                self.state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
                return self.status()
            finally:
                self._is_indexing = False

    def search(self, query: str, top_k: int | None = None) -> list[dict]:
        if self.collection.count() == 0:
            return []
        count = min(top_k or self.settings.retrieval_top_k, self.collection.count())
        result = self.collection.query(query_embeddings=self._embed([query]), n_results=count, include=["documents", "metadatas", "distances"])
        matches: list[dict] = []
        for text, metadata, distance in zip(result.get("documents", [[]])[0], result.get("metadatas", [[]])[0], result.get("distances", [[]])[0]):
            matches.append({
                "source": str(metadata.get("source", "未知资料")),
                "page": int(metadata.get("page", 0)) or None,
                "snippet": text[:420],
                "score": round(max(0.0, 1 - float(distance)), 4),
                "text": text,
            })
        return matches
