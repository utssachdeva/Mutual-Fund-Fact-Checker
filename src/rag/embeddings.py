"""Local BGE embedder shared by offline indexing and online retrieval.

Passages are embedded as raw text. Queries may use the BGE instruction prefix.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Sequence

from src import config

# BGE retrieval hint for short queries → passages. Never prefix document texts.
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


@lru_cache(maxsize=2)
def _load_model(model_name: str):
    from sentence_transformers import SentenceTransformer

    # Prefer local HuggingFace cache to avoid slow network metadata checks on startup.
    try:
        return SentenceTransformer(model_name, local_files_only=True)
    except OSError:
        return SentenceTransformer(model_name)


def get_embedding_model(model_name: str | None = None):
    name = (model_name or config.EMBEDDING_MODEL or "").strip()
    if not name:
        raise RuntimeError(
            "EMBEDDING_MODEL is empty. Set it in .env "
            "(default: BAAI/bge-small-en-v1.5)."
        )
    return _load_model(name)


def embed_documents(
    texts: Sequence[str],
    *,
    model_name: str | None = None,
) -> list[list[float]]:
    """Embed passage texts with no instruction prefix."""
    if not texts:
        return []
    model = get_embedding_model(model_name)
    vectors = model.encode(
        list(texts),
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return [vector.tolist() for vector in vectors]


def embed_query(
    text: str,
    *,
    model_name: str | None = None,
    use_instruction: bool | None = None,
) -> list[float]:
    """Embed a user query. Instruction prefix is on by default for BGE models."""
    apply_instruction = (
        config.EMBEDDING_QUERY_INSTRUCTION
        if use_instruction is None
        else use_instruction
    )
    payload = f"{QUERY_INSTRUCTION}{text}" if apply_instruction else text
    model = get_embedding_model(model_name)
    vector = model.encode(
        payload,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return vector.tolist()
