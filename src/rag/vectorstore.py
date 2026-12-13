"""Chroma persistence wrapper with metadata filters for scheme-scoped retrieval."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import chromadb

from src import config

COLLECTION_NAME = "mf_chunks"

# Chroma metadata values must be str | int | float | bool (no None).
_NULL_SENTINEL = ""


def _meta_value(value: Any) -> str | int | float | bool:
    if value is None:
        return _NULL_SENTINEL
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    return str(value)


def chunk_to_metadata(chunk: dict[str, Any]) -> dict[str, str | int | float | bool]:
    """Flatten chunk fields into Chroma-safe metadata (text stored separately)."""
    return {
        "chunk_id": _meta_value(chunk.get("chunk_id")),
        "scheme_id": _meta_value(chunk.get("scheme_id")),
        "scheme_name": _meta_value(chunk.get("scheme_name")),
        "amc": _meta_value(chunk.get("amc")),
        "attribute": _meta_value(chunk.get("attribute")),
        "section": _meta_value(chunk.get("section")),
        "retrieval_role": _meta_value(chunk.get("retrieval_role")),
        "value": _meta_value(chunk.get("value")),
        "source_url": _meta_value(chunk.get("source_url")),
        "factsheet_url": _meta_value(chunk.get("factsheet_url")),
        "last_updated": _meta_value(chunk.get("last_updated")),
        "scraped_at": _meta_value(chunk.get("scraped_at")),
    }


def metadata_to_chunk(metadata: dict[str, Any], *, document: str, score: float) -> dict[str, Any]:
    """Rebuild a chunk-like dict from Chroma metadata + document text."""
    section = metadata.get("section")
    factsheet = metadata.get("factsheet_url")
    return {
        "chunk_id": metadata.get("chunk_id") or None,
        "scheme_id": metadata.get("scheme_id") or None,
        "scheme_name": metadata.get("scheme_name") or None,
        "amc": metadata.get("amc") or None,
        "attribute": metadata.get("attribute") or None,
        "section": None if section in (None, _NULL_SENTINEL) else section,
        "retrieval_role": metadata.get("retrieval_role") or None,
        "value": metadata.get("value") if metadata.get("value") not in (None, _NULL_SENTINEL) else None,
        "text": document,
        "source_url": metadata.get("source_url") or None,
        "factsheet_url": None if factsheet in (None, _NULL_SENTINEL) else factsheet,
        "last_updated": metadata.get("last_updated") or None,
        "scraped_at": metadata.get("scraped_at") or None,
        "score": score,
    }


def build_where_filter(
    *,
    scheme_id: str | None = None,
    attribute: str | None = None,
    retrieval_role: str | None = None,
    section: str | None = None,
) -> dict[str, Any] | None:
    """Build a Chroma `where` filter from resolver fields."""
    clauses: list[dict[str, Any]] = []
    if scheme_id:
        clauses.append({"scheme_id": scheme_id})
    if attribute:
        clauses.append({"attribute": attribute})
    if retrieval_role:
        clauses.append({"retrieval_role": retrieval_role})
    if section:
        clauses.append({"section": section})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


class VectorStore:
    """Thin Chroma client for upsert + filtered similarity search."""

    def __init__(
        self,
        *,
        persist_dir: Path | None = None,
        collection_name: str = COLLECTION_NAME,
    ) -> None:
        self.persist_dir = Path(persist_dir or config.INDEX_DIR)
        self.collection_name = collection_name
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self.persist_dir))
        self._collection: Any | None = None

    @property
    def collection(self) -> Any:
        if self._collection is None:
            self._collection = self._client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    def reset(self) -> None:
        """Drop and recreate the collection so re-index is idempotent."""
        try:
            self._client.delete_collection(self.collection_name)
        except Exception:
            pass
        self._collection = None
        _ = self.collection

    def count(self) -> int:
        return int(self.collection.count())

    def upsert_chunks(
        self,
        chunks: list[dict[str, Any]],
        embeddings: list[list[float]],
    ) -> int:
        if len(chunks) != len(embeddings):
            raise ValueError(
                f"Chunk/embedding length mismatch: {len(chunks)} vs {len(embeddings)}"
            )
        if not chunks:
            return 0

        ids = [str(chunk["chunk_id"]) for chunk in chunks]
        documents = [str(chunk["text"]) for chunk in chunks]
        metadatas = [chunk_to_metadata(chunk) for chunk in chunks]
        self.collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        return len(ids)

    def query(
        self,
        *,
        query_embedding: list[float],
        n_results: int = 4,
        where: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Return hits as chunk dicts with cosine similarity `score` (higher is better)."""
        kwargs: dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": max(1, n_results),
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        raw = self.collection.query(**kwargs)
        ids = (raw.get("ids") or [[]])[0]
        documents = (raw.get("documents") or [[]])[0]
        metadatas = (raw.get("metadatas") or [[]])[0]
        distances = (raw.get("distances") or [[]])[0]

        hits: list[dict[str, Any]] = []
        for doc_id, document, metadata, distance in zip(
            ids, documents, metadatas, distances, strict=False
        ):
            # Cosine space in Chroma: distance ~= 1 - cosine_similarity.
            score = 1.0 - float(distance)
            meta = dict(metadata or {})
            if doc_id and not meta.get("chunk_id"):
                meta["chunk_id"] = doc_id
            hits.append(
                metadata_to_chunk(meta, document=document or "", score=score)
            )
        return hits


@lru_cache(maxsize=4)
def _cached_store(persist_dir_str: str, collection_name: str) -> VectorStore:
    return VectorStore(persist_dir=Path(persist_dir_str), collection_name=collection_name)


def get_vector_store(
    *,
    persist_dir: Path | None = None,
    collection_name: str = COLLECTION_NAME,
) -> VectorStore:
    """Return a cached VectorStore client for ``persist_dir`` to avoid re-opening SQLite/HNSW."""
    target = Path(persist_dir or config.INDEX_DIR).resolve()
    return _cached_store(str(target), collection_name)
