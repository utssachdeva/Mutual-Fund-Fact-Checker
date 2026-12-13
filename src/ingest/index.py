"""Embed processed chunks and upsert into the local Chroma index.

Usage:
  python -m src.ingest.index
  python -m src.ingest.index --smoke
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from src import config
from src.guardrails.logger import get_logger
from src.ingest.chunk import CHUNKS_JSONL_NAME
from src.rag.embeddings import embed_documents
from src.rag.vectorstore import VectorStore

logger = get_logger(__name__)

REQUIRED_KEYS = ("scheme_id", "attribute", "source_url", "retrieval_role", "chunk_id", "text")


def chunks_jsonl_path() -> Path:
    return config.PROCESSED_DIR / CHUNKS_JSONL_NAME


def load_chunks(path: Path | None = None) -> list[dict[str, Any]]:
    jsonl = path or chunks_jsonl_path()
    if not jsonl.is_file():
        raise FileNotFoundError(
            f"Missing {jsonl}. Run Phase 1 chunking first (`python -m src.ingest`)."
        )
    chunks: list[dict[str, Any]] = []
    for line_no, raw in enumerate(jsonl.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        try:
            chunks.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON on line {line_no} of {jsonl}") from exc
    return chunks


def validate_index_chunks(chunks: list[dict[str, Any]]) -> None:
    """Fail the build if metadata or corpus size is wrong for the current snapshot."""
    if not chunks:
        raise RuntimeError("No chunks to index")

    expected = config.EXPECTED_CHUNK_COUNT
    if expected is not None and len(chunks) != expected:
        raise RuntimeError(
            f"Expected {expected} chunks for the current corpus, found {len(chunks)}"
        )

    seen_ids: set[str] = set()
    for chunk in chunks:
        chunk_id = chunk.get("chunk_id")
        for key in REQUIRED_KEYS:
            if not chunk.get(key):
                raise RuntimeError(f"Chunk missing required key '{key}': {chunk_id}")
        if chunk_id in seen_ids:
            raise RuntimeError(f"Duplicate chunk_id: {chunk_id}")
        seen_ids.add(str(chunk_id))


def build_index(
    *,
    chunks_path: Path | None = None,
    reset: bool = True,
) -> dict[str, Any]:
    """Load chunks.jsonl, embed with EMBEDDING_MODEL, upsert into data/index/."""
    chunks = load_chunks(chunks_path)
    validate_index_chunks(chunks)

    model_name = config.EMBEDDING_MODEL
    if not model_name:
        raise RuntimeError("EMBEDDING_MODEL is not configured")

    logger.info(
        "Indexing %s chunks with %s → %s",
        len(chunks),
        model_name,
        config.INDEX_DIR,
    )
    texts = [str(chunk["text"]) for chunk in chunks]
    embeddings = embed_documents(texts, model_name=model_name)

    store = VectorStore(persist_dir=config.INDEX_DIR)
    if reset:
        store.reset()
    count = store.upsert_chunks(chunks, embeddings)
    if store.count() != count:
        raise RuntimeError(
            f"Index count mismatch after upsert: store={store.count()} upserted={count}"
        )

    summary = {
        "chunks_indexed": count,
        "embedding_model": model_name,
        "index_dir": str(config.INDEX_DIR),
        "primary": sum(1 for c in chunks if c.get("retrieval_role") == "primary"),
        "secondary": sum(1 for c in chunks if c.get("retrieval_role") == "secondary"),
    }
    logger.info(
        "Index ready: %s vectors (%s primary, %s secondary)",
        summary["chunks_indexed"],
        summary["primary"],
        summary["secondary"],
    )
    return summary


def run_smoke_checks() -> list[dict[str, Any]]:
    """Seeded retrieval checks against the built index (no chat LLM)."""
    from src import config
    from src.rag.retriever import retrieve
    from src.rag.resolver import resolve

    cases = [
        {
            "name": "large_cap_expense",
            "query": "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
            "scheme_id": "hdfc-large-cap-fund-direct-growth",
            "attribute": "expense_ratio",
            "expect_scheme": "hdfc-large-cap-fund-direct-growth",
            "expect_attribute": "expense_ratio",
            "expect_role": "primary",
        },
        {
            "name": "mid_cap_exit_load",
            "query": "What is the exit load for HDFC Mid Cap Fund Direct Growth?",
            "scheme_id": "hdfc-mid-cap-fund-direct-growth",
            "attribute": "exit_load",
            "expect_scheme": "hdfc-mid-cap-fund-direct-growth",
            "expect_attribute": "exit_load",
            "expect_role": "primary",
        },
        {
            "name": "small_cap_min_sip",
            "query": "What is the minimum SIP amount for HDFC Small Cap Fund Direct Growth?",
            "scheme_id": "hdfc-small-cap-fund-direct-growth",
            "attribute": "min_sip",
            "expect_scheme": "hdfc-small-cap-fund-direct-growth",
            "expect_attribute": "min_sip",
            "expect_role": "primary",
        },
        {
            "name": "multi_cap_benchmark",
            "query": "What is the benchmark of HDFC Multi Cap Fund Direct Growth?",
            "scheme_id": "hdfc-multi-cap-fund-direct-growth",
            "attribute": "benchmark",
            "expect_scheme": "hdfc-multi-cap-fund-direct-growth",
            "expect_attribute": "benchmark",
            "expect_role": "primary",
        },
        {
            "name": "silver_objective_secondary",
            "query": "What is the investment objective of HDFC Silver ETF FoF Direct Growth?",
            "scheme_id": "hdfc-silver-etf-fof-direct-growth",
            "attribute": "narrative",
            "section": "investment_objective",
            "expect_scheme": "hdfc-silver-etf-fof-direct-growth",
            "expect_attribute": "narrative",
            "expect_section": "investment_objective",
            "expect_role": "secondary",
        },
        {
            "name": "cross_scheme_trap",
            "query": "expense ratio of HDFC Large Cap Fund",
            "scheme_id": "hdfc-large-cap-fund-direct-growth",
            "attribute": "expense_ratio",
            "expect_scheme": "hdfc-large-cap-fund-direct-growth",
            "expect_not_scheme": "hdfc-small-cap-fund-direct-growth",
            "expect_attribute": "expense_ratio",
            "expect_role": "primary",
        },
        {
            "name": "sip_collision_scoped",
            "query": "What is the minimum SIP for HDFC Mid Cap Fund?",
            "scheme_id": "hdfc-mid-cap-fund-direct-growth",
            "attribute": "min_sip",
            "expect_scheme": "hdfc-mid-cap-fund-direct-growth",
            "expect_attribute": "min_sip",
            "expect_role": "primary",
        },
        {
            "name": "riskometer_collision_scoped",
            "query": "What is the riskometer of HDFC Large Cap Fund?",
            "scheme_id": "hdfc-large-cap-fund-direct-growth",
            "attribute": "riskometer",
            "expect_scheme": "hdfc-large-cap-fund-direct-growth",
            "expect_attribute": "riskometer",
            "expect_role": "primary",
        },
        {
            "name": "scheme_only_prefers_primary",
            "query": "Tell me facts about HDFC Large Cap Fund Direct Growth",
            "scheme_id": "hdfc-large-cap-fund-direct-growth",
            "attribute": None,
            "expect_scheme": "hdfc-large-cap-fund-direct-growth",
            "expect_role": "primary",
        },
        {
            "name": "nonsense_below_gate",
            "query": "zzxqv foobar quantum banana prospectus xyzzy 99999",
            "scheme_id": "hdfc-large-cap-fund-direct-growth",
            "attribute": "expense_ratio",
            "expect_empty": True,
        },
        {
            "name": "unresolved_scheme_refuses",
            "query": "What is the expense ratio?",
            "scheme_id": None,
            "attribute": "expense_ratio",
            "expect_empty": True,
        },
    ]

    print(f"MIN_RETRIEVAL_SCORE={config.MIN_RETRIEVAL_SCORE}")
    results: list[dict[str, Any]] = []
    for case in cases:
        resolution = resolve(
            scheme_id=case.get("scheme_id"),
            attribute=case.get("attribute"),
            query=case["query"],
            section=case.get("section"),
        )
        hits = retrieve(case["query"], resolution)
        top = hits[0] if hits else None
        ok = True
        reasons: list[str] = []
        if case.get("expect_empty"):
            if hits:
                ok = False
                reasons.append(
                    f"expected empty, got {top.get('chunk_id')} score={top.get('score')}"
                )
        elif top is None:
            ok = False
            reasons.append("no hits")
        else:
            if case.get("expect_scheme") and top.get("scheme_id") != case["expect_scheme"]:
                ok = False
                reasons.append(
                    f"scheme={top.get('scheme_id')} != {case['expect_scheme']}"
                )
            if case.get("expect_not_scheme") and top.get("scheme_id") == case["expect_not_scheme"]:
                ok = False
                reasons.append(f"leaked scheme {case['expect_not_scheme']}")
            if case.get("expect_attribute") and top.get("attribute") != case["expect_attribute"]:
                ok = False
                reasons.append(
                    f"attribute={top.get('attribute')} != {case['expect_attribute']}"
                )
            if case.get("expect_role") and top.get("retrieval_role") != case["expect_role"]:
                ok = False
                reasons.append(
                    f"role={top.get('retrieval_role')} != {case['expect_role']}"
                )
            if case.get("expect_section") and top.get("section") != case["expect_section"]:
                ok = False
                reasons.append(
                    f"section={top.get('section')} != {case['expect_section']}"
                )

        row = {
            "name": case["name"],
            "ok": ok,
            "score": None if top is None else top.get("score"),
            "chunk_id": None if top is None else top.get("chunk_id"),
            "reasons": reasons,
        }
        results.append(row)
        status = "PASS" if ok else "FAIL"
        score_txt = "n/a" if top is None else f"{top.get('score'):.4f}"
        print(f"[{status}] {case['name']} score={score_txt} chunk={row['chunk_id']}")
        if reasons:
            print(f"       {'; '.join(reasons)}")

    failed = [r for r in results if not r["ok"]]
    if failed:
        raise RuntimeError(f"Smoke checks failed: {[r['name'] for r in failed]}")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Chroma index from processed chunks")
    parser.add_argument(
        "--no-reset",
        action="store_true",
        help="Upsert without deleting the existing collection first",
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Run seeded retrieval smoke checks after indexing",
    )
    parser.add_argument(
        "--smoke-only",
        action="store_true",
        help="Skip indexing; only run smoke checks against the existing index",
    )
    args = parser.parse_args()

    if not args.smoke_only:
        summary = build_index(reset=not args.no_reset)
        print(
            f"Indexed {summary['chunks_indexed']} chunks "
            f"({summary['primary']} primary, {summary['secondary']} secondary) "
            f"with {summary['embedding_model']}"
        )
        print(f"Index dir: {summary['index_dir']}")

    if args.smoke or args.smoke_only:
        print("==> Smoke checks")
        run_smoke_checks()
        print("All smoke checks passed")


if __name__ == "__main__":
    main()
