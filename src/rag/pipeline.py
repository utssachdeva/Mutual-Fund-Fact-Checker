"""Online orchestrator: normalize → PII → classify → branch → answer/refuse.

Deterministic code owns refusals, citations, dates, and the final accept
decision. Groq is used only for structured classification and grounded
drafting on the factual path.
"""

from __future__ import annotations

import re
from typing import Any, Callable

from src import config
from src.guardrails.advice import (
    advisory_refusal,
    insufficient_context,
    out_of_scope_refusal,
    performance_redirect,
    pii_refusal,
)
from src.guardrails.logger import get_logger
from src.guardrails.pii import scan_pii
from src.rag.classifier import Classification, classify
from src.rag.formatter import produce_answer
from src.rag.resolver import resolution_from_classifier
from src.rag.retriever import retrieve
from src.rag.vectorstore import VectorStore

logger = get_logger(__name__)

ClassifyFn = Callable[..., Classification]
RetrieveFn = Callable[..., list[dict[str, Any]]]
ProduceFn = Callable[..., dict[str, Any]]


def normalize_query(query: str) -> str:
    """Trim and collapse whitespace. Does not alter PII-shaped tokens."""
    if query is None:
        return ""
    return re.sub(r"\s+", " ", str(query)).strip()


def _too_long(query: str) -> bool:
    return len(query) > config.MAX_QUERY_CHARS


def _length_refusal() -> dict[str, Any]:
    return {
        "type": "refusal",
        "text": (
            f"Please keep your question under {config.MAX_QUERY_CHARS} characters "
            "and ask one facts-only question about an allowlisted HDFC scheme."
        ),
        "citation_url": None,
        "last_updated": None,
        "disclaimer": config.DISCLAIMER,
    }


def _empty_refusal() -> dict[str, Any]:
    return {
        "type": "refusal",
        "text": (
            "Please ask a facts-only question about an allowlisted HDFC "
            "Direct Growth scheme (for example expense ratio, exit load, or SIP minimum)."
        ),
        "citation_url": None,
        "last_updated": None,
        "disclaimer": config.DISCLAIMER,
    }


def ask(
    query: str,
    *,
    store: VectorStore | None = None,
    classify_fn: ClassifyFn | None = None,
    retrieve_fn: RetrieveFn | None = None,
    produce_fn: ProduceFn | None = None,
) -> dict[str, Any]:
    """Run the full online pipeline and return the architecture §4.2 response.

    Inject ``classify_fn`` / ``retrieve_fn`` / ``produce_fn`` in tests to avoid
    live Groq or embedding calls.
    """
    normalized = normalize_query(query)
    if not normalized:
        return _empty_refusal()
    if _too_long(normalized):
        logger.info("Query rejected: over MAX_QUERY_CHARS")
        return _length_refusal()

    # PII gate — never log the raw match; never call the LLM.
    pii = scan_pii(normalized)
    if pii.blocked:
        logger.info("Query blocked by PII gate (%s)", pii.reason)
        return pii_refusal()

    classifier = classify_fn or classify
    classification = classifier(normalized)

    intent = classification.intent
    if intent == "advisory":
        logger.info("Intent=advisory; refusal template (no generator)")
        return advisory_refusal()
    if intent == "out_of_scope":
        logger.info("Intent=out_of_scope; refusal template (no generator)")
        return out_of_scope_refusal()
    if intent == "performance":
        logger.info(
            "Intent=performance; factsheet redirect for scheme=%s (no generator)",
            classification.scheme_id,
        )
        return performance_redirect(scheme_id=classification.scheme_id)

    # factual
    payload = classification.as_dict()
    resolution = resolution_from_classifier(payload, query=normalized)
    if resolution.insufficient_context:
        logger.info("Resolver insufficient: %s", resolution.reason)
        return insufficient_context()

    retriever = retrieve_fn or retrieve
    hits = retriever(normalized, resolution, store=store)
    if not hits:
        logger.info("No context after retrieve/confidence gate; insufficient")
        return insufficient_context()

    producer = produce_fn or produce_answer
    return producer(normalized, hits)
