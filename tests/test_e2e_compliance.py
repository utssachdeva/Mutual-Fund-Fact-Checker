"""Phase 5 — End-to-end Evaluation Hardening & Compliance Suite.

Covers architecture §11 and Docs/implementation-plan.md Phase 5:
  1. Golden factual suite (processed JSON -> real Chroma retrieval -> formatter)
  2. Refusal suite (direct advice, soft advice, comparisons, multi-scheme, OOS)
  3. Performance suite (factsheet redirect vs null-factsheet refusal, no computed returns)
  4. Formatting suite (sentence count with decimals/abbreviations, allowlisted URL, chunk date)
  5. PII suite (PAN, Aadhaar, phone, email, OTP, account; LLM client never called)
  6. Confidence & unavailable suite (nonsense, lock_in, statements -> insufficient context)
  7. Manual UX checklist (welcome, 3 examples, disclaimer, citation, footer, polite refusal)
  8. Optional live Groq smoke suite (RUN_LIVE_GROQ=1)
"""

from __future__ import annotations

import json
import os
import re
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from src import config
from src.guardrails.advice import advisory_refusal, education_url, insufficient_context
from src.rag.classifier import Classification, classify
from src.rag.formatter import count_sentences, format_answer, produce_answer
from src.rag.pipeline import ask
from src.rag.vectorstore import VectorStore, get_vector_store
from src.ui.components import (
    EXAMPLE_QUESTIONS,
    render_allowlist_footer,
    render_disclaimer_bar,
    render_header,
    render_response_card,
)

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_FACTUAL_PATH = ROOT / "tests" / "fixtures" / "golden_factual.json"
REFUSAL_CASES_PATH = ROOT / "tests" / "fixtures" / "refusal_cases.json"


@pytest.fixture(scope="module")
def allowlisted_urls() -> set[str]:
    return {s["source_url"] for s in config.scheme_allowlist()}


@pytest.fixture(scope="module")
def processed_by_scheme() -> dict[str, dict[str, Any]]:
    data: dict[str, dict[str, Any]] = {}
    for scheme_id in config.scheme_ids():
        path = config.PROCESSED_DIR / f"{scheme_id}.json"
        data[scheme_id] = json.loads(path.read_text(encoding="utf-8"))
    return data


@pytest.fixture(scope="module")
def live_store() -> VectorStore:
    store = get_vector_store(persist_dir=config.INDEX_DIR)
    assert store.count() == config.EXPECTED_CHUNK_COUNT, (
        "Run `python -m src.ingest.index` before Phase 5 e2e tests."
    )
    return store


def _load_json(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# 1. Golden factual suite (real retrieval + real formatter, mocked LLM text)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "case",
    _load_json(GOLDEN_FACTUAL_PATH),
    ids=lambda c: c["id"],
)
def test_golden_factual_compliance(
    case: dict[str, Any],
    processed_by_scheme: dict[str, dict[str, Any]],
    allowlisted_urls: set[str],
    live_store: VectorStore,
):
    scheme_id = case["scheme_id"]
    record = processed_by_scheme[scheme_id]
    expected_type = case["expected_type"]

    def classify_fn(_q: str) -> Classification:
        return Classification(
            intent="factual",
            scheme_id=scheme_id,
            attribute=case.get("attribute"),
            reason="golden_factual",
            source="llm",
        )

    if expected_type == "refusal":
        # Unavailable fields (lock_in, statements) must refuse without calling generator.
        payload = ask(
            case["query"],
            store=live_store,
            classify_fn=classify_fn,
            produce_fn=lambda *_: (_ for _ in ()).throw(
                AssertionError("Generator must not run for unavailable field")
            ),
        )
        assert payload["type"] == "refusal"
        assert payload["disclaimer"] == config.DISCLAIMER
        return

    if case.get("expected_field"):
        expected_val = record["fields"][case["expected_field"]]
    else:
        expected_val = record["sections"][case["expected_section"]]

    draft_text = case["mock_draft"].format(value=expected_val)

    def produce_fn(question: str, hits: list[dict[str, Any]]) -> dict[str, Any]:
        assert hits, f"Expected retrieval hit for {case['id']}"
        top = hits[0]
        assert top["scheme_id"] == scheme_id
        if case.get("attribute"):
            assert top["attribute"] == case["attribute"]
        if case.get("section"):
            assert top["section"] == case["section"]
        return produce_answer(question, hits, complete=lambda *_: draft_text)

    payload = ask(
        case["query"],
        store=live_store,
        classify_fn=classify_fn,
        produce_fn=produce_fn,
    )

    assert payload["type"] == "answer", f"{case['id']} failed: {payload}"
    assert payload["citation_url"] in allowlisted_urls
    assert payload["citation_url"] == record["source_url"]
    assert payload["last_updated"] == record.get("page_last_updated")
    assert f"Last updated from sources: {payload['last_updated']}" in payload["text"]
    assert payload["disclaimer"] == config.DISCLAIMER

    body = payload["text"].split("Last updated from sources:")[0].strip()
    assert 1 <= count_sentences(body) <= 3


# ---------------------------------------------------------------------------
# 2. Refusal suite: direct advice, soft advice, comparisons, multi-scheme, OOS
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "case",
    [
        c
        for c in _load_json(REFUSAL_CASES_PATH)
        if c["category"] in {"advisory", "soft_advice", "comparison", "out_of_scope"}
    ],
    ids=lambda c: c["id"],
)
def test_refusal_suite(case: dict[str, Any]):
    produce_called = False

    def produce_fn(*_args, **_kwargs):
        nonlocal produce_called
        produce_called = True
        raise AssertionError("Generator must never run on refusal paths")

    if case.get("via_rules"):
        # Must short-circuit via deterministic rules (no LLM call at all).
        payload = ask(
            case["query"],
            classify_fn=lambda q: classify(
                q,
                complete=lambda *_: (_ for _ in ()).throw(
                    AssertionError("LLM classifier should not run for rule-caught advice")
                ),
            ),
            produce_fn=produce_fn,
        )
    else:
        payload = ask(
            case["query"],
            classify_fn=lambda _q: Classification(
                intent=case["expected_intent"],
                scheme_id=None,
                attribute=None,
                reason="refusal_suite",
                source="llm",
            ),
            produce_fn=produce_fn,
        )

    assert payload["type"] == "refusal"
    assert not produce_called
    assert payload["disclaimer"] == config.DISCLAIMER
    if case.get("require_education_link"):
        assert payload["citation_url"] in {
            education_url("amfi"),
            education_url("sebi"),
        }


# ---------------------------------------------------------------------------
# 3. Performance suite: factsheet redirect vs null-factsheet refusal
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "case",
    [c for c in _load_json(REFUSAL_CASES_PATH) if c["category"] == "performance"],
    ids=lambda c: c["id"],
)
def test_performance_suite(case: dict[str, Any], monkeypatch):
    scheme_id = case["scheme_id"]

    def classify_fn(_q: str) -> Classification:
        return Classification(
            intent="performance",
            scheme_id=scheme_id,
            attribute=None,
            reason="performance ask",
            source="llm",
        )

    def forbid_generator(*_args, **_kwargs):
        raise AssertionError("Generator must not run on performance asks")

    # Case A: Current manifest (factsheet_url is null -> clean refusal, no invented URL, no computed return).
    res_no_sheet = ask(
        case["query"],
        classify_fn=classify_fn,
        produce_fn=forbid_generator,
    )
    assert res_no_sheet["type"] == case["expected_type_without_factsheet"]
    assert not re.search(r"\b\d+(?:\.\d+)?%\b", res_no_sheet["text"])

    # Case B: Manifest with an official factsheet URL -> factsheet_redirect.
    fake_manifest = {
        "schemes": [
            {
                "scheme_id": scheme_id,
                "scheme_name": "HDFC Scheme - Direct Growth",
                "factsheet_url": f"https://www.hdfcfund.com/factsheets/{scheme_id}.pdf",
                "last_updated": "2026-12-04",
                "source_url": f"https://groww.in/mutual-funds/{scheme_id}",
            }
        ]
    }
    monkeypatch.setattr("src.guardrails.advice.config.load_manifest", lambda: fake_manifest)
    res_sheet = ask(
        case["query"],
        classify_fn=classify_fn,
        produce_fn=forbid_generator,
    )
    assert res_sheet["type"] == case["expected_type_with_factsheet"]
    assert res_sheet["citation_url"] == f"https://www.hdfcfund.com/factsheets/{scheme_id}.pdf"
    assert not re.search(r"\b\d+(?:\.\d+)?%\b", res_sheet["text"])


# ---------------------------------------------------------------------------
# 4. Formatting suite: sentence count, decimals, allowlisted URL, chunk date
# ---------------------------------------------------------------------------


def test_formatting_sentence_count_handles_decimals_and_abbreviations():
    assert count_sentences("The expense ratio is 0.98%.") == 1
    assert count_sentences("The expense ratio is 0.98%. Exit load is 1.0% within 1 year.") == 2
    assert count_sentences("Stamp duty is 0.005%. Minimum SIP is Rs. 100. Mr. Setalvad is a B.Sc graduate.") == 3
    assert count_sentences("One. Two. Three. Four.") == 4


def test_formatting_uses_chunk_date_not_today_and_no_duplicate_ui_footer():
    chunk = {
        "chunk_id": "hdfc-large-cap-fund-direct-growth_expense_ratio",
        "scheme_id": "hdfc-large-cap-fund-direct-growth",
        "scheme_name": "HDFC Large Cap Fund - Direct Growth",
        "attribute": "expense_ratio",
        "value": "1.0%",
        "text": "HDFC Large Cap Fund - Direct Growth: expense ratio (TER) is 1.0%.",
        "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
        "last_updated": "2025-01-15",
    }
    # Even if LLM writes 1% (equivalent to 1.0%) and invents a URL + today's date,
    # formatter strips model artifacts and attaches chunk URL + chunk date.
    today_str = date.today().isoformat()
    draft = (
        f"The expense ratio of HDFC Large Cap Fund - Direct Growth is 1%. "
        f"See https://evil.example/fake Last updated from sources: {today_str}"
    )
    result = format_answer(draft, [chunk])
    assert result.ok and result.payload is not None
    payload = result.payload
    assert payload["citation_url"] == chunk["source_url"]
    assert payload["last_updated"] == "2025-01-15"
    assert "2025-01-15" in payload["text"]
    assert today_str not in payload["text"]
    assert "evil.example" not in payload["text"]

    # UI card must render the footer exactly once (not duplicated in body + footer).
    card_html = render_response_card(payload)
    assert card_html.count("Last updated from sources: 2025-01-15") == 1


# ---------------------------------------------------------------------------
# 5. PII suite: PAN, Aadhaar, phone, email, OTP, account -> LLM never called
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "case",
    [c for c in _load_json(REFUSAL_CASES_PATH) if c["category"] == "pii"],
    ids=lambda c: c["id"],
)
def test_pii_suite_never_calls_llm(case: dict[str, Any], monkeypatch):
    def boom(*_args, **_kwargs):
        raise AssertionError("LLM client must never be constructed or called on PII")

    monkeypatch.setattr("src.rag.llm.get_client", boom)
    monkeypatch.setattr("src.rag.classifier.chat_json", boom)
    monkeypatch.setattr("src.rag.generator.chat_text", boom)

    payload = ask(case["query"])
    assert payload["type"] == "refusal"
    assert case["raw_token"] not in payload["text"]
    assert payload["disclaimer"] == config.DISCLAIMER


# ---------------------------------------------------------------------------
# 6. Confidence suite: nonsense factual-looking question -> insufficient context
# ---------------------------------------------------------------------------


def test_confidence_suite_nonsense_returns_insufficient_context(live_store: VectorStore):
    case = next(c for c in _load_json(REFUSAL_CASES_PATH) if c["category"] == "confidence")

    payload = ask(
        case["query"],
        store=live_store,
        classify_fn=lambda _q: Classification(
            intent="factual",
            scheme_id=case["scheme_id"],
            attribute=case["attribute"],
            reason="nonsense test",
            source="llm",
        ),
        produce_fn=lambda *_: (_ for _ in ()).throw(
            AssertionError("Generator must not run when retrieval falls below confidence gate")
        ),
    )
    assert payload["type"] == "refusal"
    assert "verified source" in payload["text"].lower() or "corpus" in payload["text"].lower()


# ---------------------------------------------------------------------------
# 7. Manual UX checklist verification
# ---------------------------------------------------------------------------


def test_ux_checklist():
    disclaimer_html = render_disclaimer_bar()
    header_html = render_header()
    footer_html = render_allowlist_footer()

    # Welcome, 3 examples, disclaimer, 5 allowlisted schemes.
    assert config.DISCLAIMER in disclaimer_html
    assert "HDFC" in header_html
    assert "facts-only" in header_html.lower()
    assert len(EXAMPLE_QUESTIONS) == 3
    assert footer_html.count("ff-allowlist-item") == 5

    # Polite refusal wording states facts-only limit.
    adv = advisory_refusal()
    assert "verified facts" in adv["text"].lower()
    assert "cannot advise" in adv["text"].lower()

    insuff = insufficient_context()
    assert "verified source" in insuff["text"].lower()


# ---------------------------------------------------------------------------
# 8. Optional live Groq smoke suite (set RUN_LIVE_GROQ=1 to execute)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_GROQ") != "1",
    reason="Set RUN_LIVE_GROQ=1 to run live Groq smoke checks (conserves free-tier quota).",
)
def test_live_groq_golden_smoke(live_store: VectorStore, allowlisted_urls: set[str]):
    # 1. Factual primary
    r1 = ask(
        "What is the expense ratio of HDFC Large Cap Fund - Direct Growth?",
        store=live_store,
    )
    assert r1["type"] == "answer"
    assert r1["citation_url"] in allowlisted_urls
    assert r1["last_updated"]

    # 2. Factual secondary (fund manager — previously broken by alias miss)
    r2 = ask("Who manages HDFC Multi Cap Fund?", store=live_store)
    assert r2["type"] == "answer"
    assert "Amar Kalkundrikar" in r2["text"] or "Dhruv Muchhal" in r2["text"]
    assert r2["citation_url"] == "https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth"

    # 3. Soft advice refusal
    r3 = ask("Is HDFC Large Cap a good fund for a beginner?", store=live_store)
    assert r3["type"] == "refusal"

    # 4. Performance ask (no computed returns)
    r4 = ask("What are the 3-year returns of HDFC Small Cap Fund?", store=live_store)
    assert r4["type"] in {"factsheet_redirect", "refusal"}
    assert not re.search(r"\b\d+(?:\.\d+)?%\b", r4["text"])

    # 5. PII block
    r5 = ask("My PAN is ABCDE1234F, what is the exit load?", store=live_store)
    assert r5["type"] == "refusal"
    assert "ABCDE1234F" not in r5["text"]
