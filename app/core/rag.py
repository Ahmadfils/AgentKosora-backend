"""Optional vector retrieval over exam questions (ChromaDB).

The relational database is always authoritative. RAG is disabled by default and
imports ChromaDB lazily, so the default image starts fast without heavy models.
"""

import logging
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)


class RagStore:
    def __init__(self) -> None:
        self._client: Any = None
        self._collection: Any = None
        self._init_attempted = False

    @property
    def enabled(self) -> bool:
        return settings.RAG_ENABLED

    def _get_collection(self) -> Any:
        if not self.enabled:
            return None
        if self._collection is None and not self._init_attempted:
            self._init_attempted = True
            try:
                import chromadb

                self._client = chromadb.PersistentClient(path=settings.CHROMA_PERSIST_DIRECTORY)
                self._collection = self._client.get_or_create_collection(
                    name="exam_questions", metadata={"hnsw:space": "cosine"}
                )
                logger.info("RAG store ready at %s", settings.CHROMA_PERSIST_DIRECTORY)
            except Exception as exc:  # pragma: no cover - optional dependency
                logger.warning("RAG disabled, ChromaDB unavailable: %s", exc)
                self._client = None
                self._collection = None
        return self._collection

    def add_exam_questions(self, exam_id: str, questions: list[dict[str, Any]]) -> bool:
        collection = self._get_collection()
        if collection is None or not questions:
            return False
        try:
            documents = [str(question.get("text", "")) for question in questions]
            ids = [
                f"{exam_id}_{question.get('number', index)}"
                for index, question in enumerate(questions)
            ]
            metadatas = [
                {
                    "exam_id": exam_id,
                    "question_number": int(question.get("number", index + 1)),
                    "question_type": str(question.get("type", "essay")),
                    "max_points": float(question.get("max_points", 1)),
                }
                for index, question in enumerate(questions)
            ]
            collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
            return True
        except Exception as exc:  # pragma: no cover - optional dependency
            logger.warning("RAG upsert failed: %s", exc)
            return False

    def search(self, exam_id: str, query: str, n_results: int = 5) -> list[dict[str, Any]]:
        collection = self._get_collection()
        if collection is None or not query:
            return []
        try:
            response = collection.query(
                query_texts=[query], n_results=n_results, where={"exam_id": exam_id}
            )
            documents = response.get("documents") or [[]]
            distances = response.get("distances") or [[]]
            return [
                {"text": document, "distance": distance}
                for document, distance in zip(documents[0], distances[0], strict=False)
            ]
        except Exception as exc:  # pragma: no cover - optional dependency
            logger.warning("RAG query failed: %s", exc)
            return []

    def delete_exam(self, exam_id: str) -> None:
        collection = self._get_collection()
        if collection is None:
            return
        try:
            collection.delete(where={"exam_id": exam_id})
        except Exception as exc:  # pragma: no cover - optional dependency
            logger.warning("RAG delete failed: %s", exc)

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "ready": self._collection is not None,
        }

    def shutdown(self) -> None:
        self._collection = None
        self._client = None


rag_store = RagStore()
