"""Phase 2 retrieval tests: filter ladder, golden hits, confidence gate."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import config
from src.ingest.index import build_index, load_chunks, validate_index_chunks
from src.rag.resolver import resolve
from src.rag.retriever import retrieve
from src.rag.vectorstore import VectorStore

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_PATH = ROOT / "tests" / "fixtures" / "golden_retrieval.json"
TEST_INDEX_DIR = ROOT / "data" / "index" / "pytest_retriever"


@pytest.fixture(scope="session")
def indexed_store() -> VectorStore:
    """Build a disposable Chroma index once for the test session."""
    chunks = load_chunks()
    validate_index_chunks(chunks)

    index_dir = TEST_INDEX_DIR
    index_dir.mkdir(parents=True, exist_ok=True)

    previous = config.INDEX_DIR
    try:
        config.INDEX_DIR = index_dir  # type: ignore[misc]
        summary = build_index(reset=True)
    finally:
        config.INDEX_DIR = previous  # type: ignore[misc]

    assert summary["chunks_indexed"] == config.EXPECTED_CHUNK_COUNT
    store = VectorStore(persist_dir=index_dir)
    assert store.count() == config.EXPECTED_CHUNK_COUNT
    return store


@pytest.fixture(scope="session")
def golden_cases() -> list[dict]:
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))


def test_chunks_jsonl_ready_for_index():
    chunks = load_chunks()
    validate_index_chunks(chunks)
    assert len(chunks) == 50
    assert sum(1 for c in chunks if c["retrieval_role"] == "primary") == 30
    assert sum(1 for c in chunks if c["retrieval_role"] == "secondary") == 20


def test_min_retrieval_score_calibrated():
    assert config.MIN_RETRIEVAL_SCORE is not None
    assert 0.55 <= float(config.MIN_RETRIEVAL_SCORE) <= 0.60


def test_resolver_unknown_scheme_is_insufficient():
    resolution = resolve(scheme_id="acme-fake-fund", attribute="expense_ratio")
    assert resolution.insufficient_context is True
    assert resolution.scheme_id is None


def test_resolver_alias_backfills_scheme():
    resolution = resolve(
        scheme_id=None,
        attribute=None,
        query="What is the TER of HDFC large cap direct growth?",
    )
    assert resolution.scheme_id == "hdfc-large-cap-fund-direct-growth"
    assert resolution.attribute == "expense_ratio"
    assert resolution.mode == "primary"


def test_resolver_primary_does_not_select_secondary():
    resolution = resolve(
        scheme_id="hdfc-mid-cap-fund-direct-growth",
        attribute="expense_ratio",
    )
    assert resolution.retrieval_role == "primary"
    assert resolution.section is None
    assert resolution.mode == "primary"


def test_resolver_scheme_only_mode_when_attribute_missing():
    resolution = resolve(
        scheme_id="hdfc-large-cap-fund-direct-growth",
        attribute=None,
        query="Tell me facts about HDFC Large Cap Fund Direct Growth",
    )
    assert resolution.mode == "scheme_only"
    assert resolution.scheme_id == "hdfc-large-cap-fund-direct-growth"
    assert resolution.attribute is None
    assert resolution.retrieval_role is None


def test_resolver_unresolved_scheme_refuses_corpus_wide():
    resolution = resolve(scheme_id=None, attribute="expense_ratio", query="What is the expense ratio?")
    assert resolution.insufficient_context is True
    assert resolution.mode == "none"


@pytest.mark.parametrize("case_index", range(11))
def test_golden_retrieval(
    indexed_store: VectorStore,
    golden_cases: list[dict],
    case_index: int,
    monkeypatch,
):
    case = golden_cases[case_index]
    monkeypatch.setattr(config, "INDEX_DIR", TEST_INDEX_DIR)

    if case.get("force_min_score") is not None:
        monkeypatch.setattr(config, "MIN_RETRIEVAL_SCORE", float(case["force_min_score"]))

    resolution = resolve(
        scheme_id=case.get("scheme_id"),
        attribute=case.get("attribute"),
        section=case.get("section"),
        query=case["query"],
    )
    hits = retrieve(case["query"], resolution, store=indexed_store)

    if case.get("expect_empty"):
        assert hits == [], f"Expected empty for {case['id']}, got {hits[:1]}"
        return

    assert hits, f"Expected hits for {case['id']}"
    top = hits[0]
    if case.get("expect_scheme_id"):
        assert top["scheme_id"] == case["expect_scheme_id"]
    if case.get("forbid_scheme_id"):
        assert top["scheme_id"] != case["forbid_scheme_id"]
    if case.get("expect_attribute"):
        assert top["attribute"] == case["expect_attribute"]
    if case.get("expect_section"):
        assert top["section"] == case["expect_section"]
    if case.get("expect_retrieval_role"):
        assert top["retrieval_role"] == case["expect_retrieval_role"]
    if case.get("forbid_retrieval_role"):
        assert top["retrieval_role"] != case["forbid_retrieval_role"]
    assert top.get("source_url")
    assert config.MIN_RETRIEVAL_SCORE is None or top["score"] >= config.MIN_RETRIEVAL_SCORE


def test_embedding_model_is_not_chat_model():
    assert config.EMBEDDING_MODEL
    assert config.EMBEDDING_MODEL != config.LLM_MODEL
    assert "bge-small" in config.EMBEDDING_MODEL


def test_resolver_and_retriever_multi_attribute_same_scheme(indexed_store: VectorStore):
    query = "What is the expense ratio and exit load of HDFC Large Cap Fund Direct Growth?"
    resolution = resolve(
        scheme_id="hdfc-large-cap-fund-direct-growth",
        attribute="expense_ratio",  # even if classifier picks only one attribute
        query=query,
    )
    assert resolution.mode == "multi_primary"
    assert resolution.scheme_id == "hdfc-large-cap-fund-direct-growth"
    assert set(resolution.attributes) == {"expense_ratio", "exit_load"}

    hits = retrieve(query, resolution, store=indexed_store)
    hit_attrs = {h["attribute"] for h in hits}
    assert {"expense_ratio", "exit_load"}.issubset(hit_attrs)
    assert all(h["scheme_id"] == "hdfc-large-cap-fund-direct-growth" for h in hits)
