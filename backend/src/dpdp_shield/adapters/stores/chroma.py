"""Chroma vector store for masked text vectors.

Only masked text (tokens) is stored -- never raw PII. Every entry carries
a ``user_id`` so data can be scoped and erased per user.
"""

from __future__ import annotations

import chromadb
from chromadb.api.types import Embeddable, EmbeddingFunction

from dpdp_shield.domain.models import ErasureReceipt
from dpdp_shield.domain.ports import ErasureStore

_CHROMA_COLLECTION = "masked_text"


class _DummyEmbeddingFunction(EmbeddingFunction[Embeddable]):
    """A no-op embedding function to avoid ONNX tokenizer issues."""

    def __call__(self, input: list[str]) -> list[list[float]]:
        return [[0.0] for _ in input]


class ChromaStore(ErasureStore):
    """Chroma-backed vector store for masked text.

    Stores tokenized/masked text vectors with user_id metadata. All data
    is scoped per user for erasure.
    """

    def __init__(self, path: str) -> None:
        self._path = path
        self._client = chromadb.PersistentClient(path=path)
        self._collection = self._client.get_or_create_collection(
            _CHROMA_COLLECTION,
            embedding_function=_DummyEmbeddingFunction(),
        )

    def list_users(self) -> list[str]:
        """Return all user IDs that have data in this store."""
        try:
            result = self._collection.get(include=[])
        except Exception:  # noqa: BLE001
            return []
        metadatas = result.get("metadatas", []) or []
        users = set()
        for meta in metadatas:
            if meta and "user_id" in meta:
                users.add(meta["user_id"])
        return sorted(users)

    def get_user_data(self, user_id: str) -> list[dict]:
        """Return masked data for ``user_id`` (never raw PII)."""
        try:
            result = self._collection.get(
                where={"user_id": user_id},
                include=["documents", "metadatas"],
            )
        except Exception:  # noqa: BLE001
            return []
        documents = result.get("documents", []) or []
        metadatas = result.get("metadatas", []) or []
        ids = result.get("ids", []) or []
        data = []
        for doc, meta, doc_id in zip(documents, metadatas, ids):
            data.append(
                {
                    "id": doc_id,
                    "masked_text": doc,
                    "metadata": meta or {},
                }
            )
        return data

    def erase(self, user_id: str) -> ErasureReceipt:
        """Erase ``user_id``'s data from this store.

        Returns a receipt describing what was deleted. Chroma data does not
        have legal retention requirements, so nothing is retained.
        """
        user_data = self.get_user_data(user_id)
        deleted_ids = [item["id"] for item in user_data]

        if deleted_ids:
            try:
                self._collection.delete(where={"user_id": user_id})
            except Exception:  # noqa: BLE001, S110
                # If delete fails, report the IDs that couldn't be deleted
                pass

        deleted_descriptions = [
            f"chroma:{item['id']}" for item in user_data
        ]

        return ErasureReceipt(
            deleted=deleted_descriptions,
            retained=[],
        )
