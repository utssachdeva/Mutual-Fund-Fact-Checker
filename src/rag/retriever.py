"""Scheme-scoped vector retrieval with the Phase 2 filter ladder + score gate.

Filter ladder (production — never attribute-only or corpus-wide):
  1. scheme unresolved → no context
  2. primary attribute → scheme + attribute + role=primary (n_results=1)
  3. narrative/section → scheme + narrative + role=secondary (+ section)
  4. scheme known, attr null → scheme-only (TOP_K); prefer primary hits
  5. else → no context
"""

from __future__ import annotations

from typing import Any

from src import config
from src.guardrails.logger import get_logger
from src.rag.embeddings import embed_query
from src.rag.resolver import Resolution, resolve
from src.rag.vectorstore import VectorStore, build_where_filter, get_vector_store

logger = get_logger(__name__)


def _min_score() -> float | None:
    return config.MIN_RETRIEVAL_SCORE


def _apply_confidence_gate(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    threshold = _min_score()
    if threshold is None or not hits:
        return hits
    best = hits[0].get("score")
    if best is None or float(best) < float(threshold):
        logger.info(
            "Retrieval below MIN_RETRIEVAL_SCORE (%.4f < %.4f); returning no context",
            float(best) if best is not None else -1.0,
            float(threshold),
        )
        return []
    return hits


def _prefer_primary(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Scheme-only fallback: rank primary hits above secondary, score within each band."""
    primaries = sorted(
        (h for h in hits if h.get("retrieval_role") == "primary"),
        key=lambda h: float(h.get("score") or 0.0),
        reverse=True,
    )
    secondaries = sorted(
        (h for h in hits if h.get("retrieval_role") != "primary"),
        key=lambda h: float(h.get("score") or 0.0),
        reverse=True,
    )
    return primaries + secondaries


def _n_results_for(resolution: Resolution, top_k: int) -> int:
    if resolution.mode == "primary":
        return 1
    if resolution.mode == "secondary":
        return min(3, max(1, top_k))
    if resolution.mode == "scheme_only":
        return max(1, top_k)
    return max(1, top_k)


def retrieve(
    query: str,
    resolution: Resolution | None = None,
    *,
    top_k: int | None = None,
    store: VectorStore | None = None,
) -> list[dict[str, Any]]:
    """Embed the query and return filtered hits above the confidence threshold.

    Returns an empty list when the resolver marks insufficient context, when
    no vectors match the filter, or when the best score is below threshold.
    """
    if not query or not str(query).strip():
        return []

    resolved = resolution or resolve(query=query)
    if resolved.insufficient_context or resolved.mode == "none":
        logger.info("Resolver blocked retrieval: %s", resolved.reason)
        return []

    if resolved.scheme_id is None:
        # Hard rule: never search the whole corpus when scheme is unknown.
        logger.info("No scheme_id; refusing unscoped retrieval")
        return []

    vector_store = store or get_vector_store(persist_dir=config.INDEX_DIR)
    if vector_store.count() == 0:
        raise RuntimeError(
            f"Vector index is empty at {config.INDEX_DIR}. "
            "Run `python -m src.ingest.index` first."
        )

    query_embedding = embed_query(query.strip())

    if resolved.mode == "multi_primary" and resolved.attributes:
        hits = []
        seen_ids: set[str] = set()
        for attr in resolved.attributes:
            attr_where = build_where_filter(
                scheme_id=resolved.scheme_id,
                attribute=attr,
                retrieval_role="primary",
            )
            attr_hits = vector_store.query(
                query_embedding=query_embedding,
                n_results=1,
                where=attr_where,
            )
            for hit in attr_hits:
                cid = str(hit.get("chunk_id") or "")
                if (
                    hit.get("scheme_id") == resolved.scheme_id
                    and hit.get("attribute") == attr
                    and cid not in seen_ids
                ):
                    seen_ids.add(cid)
                    hits.append(hit)
        hits.sort(key=lambda h: float(h.get("score") or 0.0), reverse=True)
    else:
        # Production filters always include scheme_id. Never attribute-only / global.
        where = build_where_filter(
            scheme_id=resolved.scheme_id,
            attribute=resolved.attribute,
            retrieval_role=resolved.retrieval_role,
            section=resolved.section,
        )

        k = _n_results_for(resolved, top_k if top_k is not None else config.TOP_K)
        hits = vector_store.query(
            query_embedding=query_embedding,
            n_results=k,
            where=where,
        )

        # Never cross schemes when a scheme was resolved.
        hits = [h for h in hits if h.get("scheme_id") == resolved.scheme_id]

        if resolved.mode == "scheme_only":
            hits = _prefer_primary(hits)
        elif resolved.attribute and hits:
            exact = [h for h in hits if h.get("attribute") == resolved.attribute]
            if exact:
                hits = exact

    gated = _apply_confidence_gate(hits)
    if gated:
        logger.info(
            "Retrieved %s hit(s); mode=%s top=%s score=%.4f",
            len(gated),
            resolved.mode,
            gated[0].get("chunk_id"),
            float(gated[0].get("score") or 0.0),
        )
    return gated


def retrieve_for_classifier(
    query: str,
    classifier_payload: dict[str, Any],
    **kwargs: Any,
) -> list[dict[str, Any]]:
    """Phase 3 helper: resolve classifier JSON then retrieve."""
    from src.rag.resolver import resolution_from_classifier

    resolution = resolution_from_classifier(classifier_payload, query=query)
    return retrieve(query, resolution, **kwargs)
