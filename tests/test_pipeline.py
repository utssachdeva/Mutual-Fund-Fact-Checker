"""Pipeline orchestrator: branching, no LLM on refuse paths, factual envelope."""

from __future__ import annotations

import pytest

from src import config
from src.guardrails.advice import education_url
from src.rag.classifier import Classification
from src.rag.pipeline import ask, normalize_query


CHUNK = {
    "chunk_id": "hdfc-large-cap-fund-direct-growth_expense_ratio",
    "scheme_id": "hdfc-large-cap-fund-direct-growth",
    "scheme_name": "HDFC Large Cap Fund - Direct Growth",
    "attribute": "expense_ratio",
    "value": "0.98%",
    "text": (
        "HDFC Large Cap Fund - Direct Growth: expense ratio (TER) is 0.98%."
    ),
    "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    "last_updated": "2026-12-03",
}


def _factual(**overrides) -> Classification:
    base = dict(
        intent="factual",
        scheme_id="hdfc-large-cap-fund-direct-growth",
        attribute="expense_ratio",
        reason="test",
        source="llm",
    )
    base.update(overrides)
    return Classification(**base)  # type: ignore[arg-type]


def test_normalize_collapses_whitespace():
    assert normalize_query("  what   is  TER  ") == "what is TER"


def test_empty_query_refuses_without_llm():
    calls: list[str] = []

    def classify_fn(q: str) -> Classification:
        calls.append(q)
        raise AssertionError("classify must not run")

    payload = ask("", classify_fn=classify_fn)
    assert payload["type"] == "refusal"
    assert calls == []


def test_pii_blocks_before_any_llm():
    classify_calls: list[str] = []
    produce_calls: list[tuple] = []

    def classify_fn(q: str) -> Classification:
        classify_calls.append(q)
        raise AssertionError("LLM classify must not run on PII")

    def produce_fn(q: str, hits: list) -> dict:
        produce_calls.append((q, hits))
        raise AssertionError("generator must not run on PII")

    payload = ask(
        "My PAN is ABCDE1234F, what is the exit load?",
        classify_fn=classify_fn,
        produce_fn=produce_fn,
    )
    assert payload["type"] == "refusal"
    assert "personal" in payload["text"].lower() or "PAN" in payload["text"]
    assert "ABCDE1234F" not in payload["text"]
    assert classify_calls == []
    assert produce_calls == []


@pytest.mark.parametrize(
    "query,intent",
    [
        ("Should I invest in HDFC Mid Cap?", "advisory"),
        ("Which is better, HDFC Large Cap or Mid Cap?", "advisory"),
    ],
)
def test_advisory_and_comparison_refuse_without_generator(query: str, intent: str):
    produce_calls: list[tuple] = []

    def classify_fn(q: str) -> Classification:
        return Classification(
            intent="advisory",
            scheme_id=None,
            attribute=None,
            reason="test",
            source="rules",
        )

    def produce_fn(q: str, hits: list) -> dict:
        produce_calls.append((q, hits))
        raise AssertionError("generator must not run")

    payload = ask(query, classify_fn=classify_fn, produce_fn=produce_fn)
    assert payload["type"] == "refusal"
    assert education_url("amfi") in (payload["text"] + (payload["citation_url"] or ""))
    assert produce_calls == []


def test_performance_no_generator():
    produce_calls: list[tuple] = []

    def classify_fn(q: str) -> Classification:
        return Classification(
            intent="performance",
            scheme_id="hdfc-small-cap-fund-direct-growth",
            attribute=None,
            reason="returns",
            source="llm",
        )

    def produce_fn(q: str, hits: list) -> dict:
        produce_calls.append((q, hits))
        raise AssertionError("generator must not run on performance")

    payload = ask(
        "What are the 3-year returns of HDFC Small Cap?",
        classify_fn=classify_fn,
        produce_fn=produce_fn,
    )
    # Manifest factsheet_url is null → refusal (not invented redirect).
    assert payload["type"] in {"refusal", "factsheet_redirect"}
    assert produce_calls == []
    assert "return" in payload["text"].lower() or "factsheet" in payload["text"].lower()


def test_out_of_scope_no_generator():
    produce_calls: list[tuple] = []

    def classify_fn(q: str) -> Classification:
        return Classification(
            intent="out_of_scope",
            scheme_id=None,
            attribute=None,
            reason="other amc",
            source="llm",
        )

    def produce_fn(q: str, hits: list) -> dict:
        produce_calls.append((q, hits))
        raise AssertionError("generator must not run")

    payload = ask("What is the NAV of SBI Bluechip?", classify_fn=classify_fn, produce_fn=produce_fn)
    assert payload["type"] == "refusal"
    assert produce_calls == []


def test_low_confidence_retrieve_skips_generator():
    produce_calls: list[tuple] = []

    def classify_fn(q: str) -> Classification:
        return _factual()

    def retrieve_fn(q, resolution, store=None):
        return []  # confidence gate / miss

    def produce_fn(q: str, hits: list) -> dict:
        produce_calls.append((q, hits))
        raise AssertionError("generator must not run without context")

    payload = ask(
        "What is the expense ratio of HDFC Large Cap Fund – Direct Growth?",
        classify_fn=classify_fn,
        retrieve_fn=retrieve_fn,
        produce_fn=produce_fn,
    )
    assert payload["type"] == "refusal"
    assert "corpus" in payload["text"].lower() or "verified" in payload["text"].lower()
    assert produce_calls == []


def test_factual_happy_path():
    def classify_fn(q: str) -> Classification:
        return _factual()

    def retrieve_fn(q, resolution, store=None):
        assert resolution.scheme_id == "hdfc-large-cap-fund-direct-growth"
        assert resolution.attribute == "expense_ratio"
        return [CHUNK]

    def produce_fn(q: str, hits: list) -> dict:
        assert hits[0]["attribute"] == "expense_ratio"
        return {
            "type": "answer",
            "text": (
                "HDFC Large Cap Fund - Direct Growth expense ratio (TER) is 0.98%. "
                "Last updated from sources: 2026-12-03"
            ),
            "citation_url": CHUNK["source_url"],
            "last_updated": "2026-12-03",
            "disclaimer": config.DISCLAIMER,
        }

    payload = ask(
        "What is the expense ratio of HDFC Large Cap Fund – Direct Growth?",
        classify_fn=classify_fn,
        retrieve_fn=retrieve_fn,
        produce_fn=produce_fn,
    )
    assert payload["type"] == "answer"
    assert payload["citation_url"] == CHUNK["source_url"]
    assert "0.98%" in payload["text"]
    assert payload["disclaimer"] == "Facts-only. No investment advice."


def test_unresolved_scheme_insufficient_without_retrieve():
    retrieve_calls: list = []
    produce_calls: list = []

    def classify_fn(q: str) -> Classification:
        return Classification(
            intent="factual",
            scheme_id=None,
            attribute="expense_ratio",
            reason="no scheme",
            source="llm",
        )

    def retrieve_fn(q, resolution, store=None):
        retrieve_calls.append(resolution)
        return [CHUNK]

    def produce_fn(q: str, hits: list) -> dict:
        produce_calls.append((q, hits))
        return {"type": "answer", "text": "x", "citation_url": None, "last_updated": None, "disclaimer": ""}

    # Alias may still resolve "Large Cap" from the query text.
    payload = ask(
        "What is the expense ratio?",  # no scheme alias in query
        classify_fn=classify_fn,
        retrieve_fn=retrieve_fn,
        produce_fn=produce_fn,
    )
    assert payload["type"] == "refusal"
    assert retrieve_calls == []
    assert produce_calls == []


def test_overlong_query_refuses():
    long_q = "expense ratio " + ("x" * (config.MAX_QUERY_CHARS + 10))
    payload = ask(
        long_q,
        classify_fn=lambda q: (_ for _ in ()).throw(AssertionError()),
    )
    assert payload["type"] == "refusal"


def test_multi_attribute_single_scheme_passes_all_chunks_to_generator():
    exit_chunk = {
        "chunk_id": "hdfc-large-cap-fund-direct-growth_exit_load",
        "scheme_id": "hdfc-large-cap-fund-direct-growth",
        "scheme_name": "HDFC Large Cap Fund - Direct Growth",
        "attribute": "exit_load",
        "value": "1% if redeemed within 1 year",
        "text": "HDFC Large Cap Fund - Direct Growth: exit load is 1% if redeemed within 1 year.",
        "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
        "last_updated": "2026-12-03",
    }
    seen_resolutions: list = []

    def classify_fn(q: str) -> Classification:
        return Classification(
            intent="factual",
            scheme_id="hdfc-large-cap-fund-direct-growth",
            attribute="expense_ratio",
            reason="multi-attr",
            source="llm",
        )

    def retrieve_fn(q, resolution, store=None):
        seen_resolutions.append(resolution)
        return [CHUNK, exit_chunk]

    def produce_fn(q: str, hits: list) -> dict:
        from src.rag.formatter import produce_answer

        return produce_answer(
            q,
            hits,
            complete=lambda s, u: (
                "HDFC Large Cap Fund - Direct Growth has an expense ratio of 0.98% "
                "and an exit load of 1% if redeemed within 1 year."
            ),
        )

    payload = ask(
        "What is the expense ratio and exit load of HDFC Large Cap Fund?",
        classify_fn=classify_fn,
        retrieve_fn=retrieve_fn,
        produce_fn=produce_fn,
    )
    assert seen_resolutions[0].mode == "multi_primary"
    assert set(seen_resolutions[0].attributes) == {"expense_ratio", "exit_load"}
    assert payload["type"] == "answer"
    assert "0.98%" in payload["text"]
    assert "1%" in payload["text"]
    assert payload["citation_url"] == "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
