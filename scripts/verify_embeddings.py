"""Show sample embeddings and check whether questions match the right chunks.

Two checks:
  1) Raw cosine similarity between query embedding and chunk embeddings
     (no metadata filter — proves the vectors alone rank the right text).
  2) Full Phase 2 retrieve() with scheme/attribute filters (production path).

Usage (from repo root):
  python scripts/verify_embeddings.py
  python -m src.ingest.index          # if data/index is empty
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import config
from src.ingest.index import load_chunks
from src.rag.embeddings import embed_documents, embed_query
from src.rag.resolver import resolve
from src.rag.retriever import retrieve
from src.rag.vectorstore import VectorStore


def _cosine(a: list[float], b: list[float]) -> float:
    # Vectors from BGE encode(..., normalize_embeddings=True) → dot == cosine.
    return sum(x * y for x, y in zip(a, b, strict=True))


def _preview_vector(vec: list[float], n: int = 6) -> str:
    head = ", ".join(f"{v:.4f}" for v in vec[:n])
    tail = ", ".join(f"{v:.4f}" for v in vec[-n:])
    norm = sum(v * v for v in vec) ** 0.5
    return f"dim={len(vec)}  L2={norm:.4f}  first[{head}]  last[{tail}]"


# (question, expected_chunk_id, scheme_id, attribute, optional section)
CASES: list[dict] = [
    {
        "question": "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        "expected_chunk_id": "hdfc-large-cap-fund-direct-growth_expense_ratio",
        "scheme_id": "hdfc-large-cap-fund-direct-growth",
        "attribute": "expense_ratio",
    },
    {
        "question": "What is the exit load for HDFC Mid Cap Fund?",
        "expected_chunk_id": "hdfc-mid-cap-fund-direct-growth_exit_load",
        "scheme_id": "hdfc-mid-cap-fund-direct-growth",
        "attribute": "exit_load",
    },
    {
        "question": "minimum SIP amount for HDFC Small Cap Fund Direct Growth",
        "expected_chunk_id": "hdfc-small-cap-fund-direct-growth_min_sip",
        "scheme_id": "hdfc-small-cap-fund-direct-growth",
        "attribute": "min_sip",
    },
    {
        "question": "What is the benchmark of HDFC Multi Cap Fund?",
        "expected_chunk_id": "hdfc-multi-cap-fund-direct-growth_benchmark",
        "scheme_id": "hdfc-multi-cap-fund-direct-growth",
        "attribute": "benchmark",
    },
    {
        "question": "investment objective of HDFC Silver ETF FoF",
        "expected_chunk_id": "hdfc-silver-etf-fof-direct-growth_narrative_investment_objective",
        "scheme_id": "hdfc-silver-etf-fof-direct-growth",
        "attribute": "narrative",
        "section": "investment_objective",
    },
]


def main() -> int:
    print("=" * 72)
    print("Embedding verification")
    print(f"Model: {config.EMBEDDING_MODEL}")
    print(f"MIN_RETRIEVAL_SCORE: {config.MIN_RETRIEVAL_SCORE}")
    print("=" * 72)

    chunks = load_chunks()
    by_id = {c["chunk_id"]: c for c in chunks}
    print(f"\nLoaded {len(chunks)} chunks from data/processed/chunks.jsonl")

    # --- Sample embedding dump ---
    sample_ids = [
        "hdfc-large-cap-fund-direct-growth_expense_ratio",
        "hdfc-mid-cap-fund-direct-growth_min_sip",
        "hdfc-silver-etf-fof-direct-growth_narrative_investment_objective",
    ]
    sample_chunks = [by_id[cid] for cid in sample_ids if cid in by_id]
    sample_vecs = embed_documents([c["text"] for c in sample_chunks])

    print("\n--- Sample chunk embeddings ---")
    for chunk, vec in zip(sample_chunks, sample_vecs, strict=True):
        print(f"\n[{chunk['chunk_id']}]")
        print(f"  text: {chunk['text'][:120]}{'…' if len(chunk['text']) > 120 else ''}")
        print(f"  emb:  {_preview_vector(vec)}")

    sample_q = CASES[0]["question"]
    q_vec = embed_query(sample_q)
    print("\n--- Sample query embedding ---")
    print(f"  query: {sample_q}")
    print(f"  emb:   {_preview_vector(q_vec)}")

    # --- Raw similarity ranking (no metadata filter) ---
    # Rank each question against a small candidate pool of related + distractor chunks.
    print("\n" + "=" * 72)
    print("Check 1: raw embedding cosine (no scheme/attribute filter)")
    print("=" * 72)

    # Candidate pool: one chunk per case expected id + a few distractors
    candidate_ids = [c["expected_chunk_id"] for c in CASES] + [
        "hdfc-small-cap-fund-direct-growth_expense_ratio",  # cross-scheme trap
        "hdfc-large-cap-fund-direct-growth_riskometer",
        "hdfc-mid-cap-fund-direct-growth_narrative_stamp_duty",
    ]
    # unique preserve order
    seen: set[str] = set()
    pool: list[dict] = []
    for cid in candidate_ids:
        if cid in by_id and cid not in seen:
            pool.append(by_id[cid])
            seen.add(cid)

    pool_vecs = embed_documents([c["text"] for c in pool])
    raw_pass = 0
    for case in CASES:
        qv = embed_query(case["question"])
        ranked = sorted(
            (
                (_cosine(qv, pv), chunk["chunk_id"], chunk["text"][:80])
                for chunk, pv in zip(pool, pool_vecs, strict=True)
            ),
            key=lambda row: row[0],
            reverse=True,
        )
        top_score, top_id, top_text = ranked[0]
        expected = case["expected_chunk_id"]
        ok = top_id == expected
        raw_pass += int(ok)
        status = "PASS" if ok else "FAIL"
        print(f"\n[{status}] Q: {case['question']}")
        print(f"  expected: {expected}")
        print(f"  top hit:  {top_id}  (cosine={top_score:.4f})")
        print(f"  text:     {top_text}…")
        print("  top-3:")
        for score, cid, _ in ranked[:3]:
            mark = "← expected" if cid == expected else ""
            print(f"    {score:.4f}  {cid}  {mark}")

    # --- Production retrieve() path ---
    print("\n" + "=" * 72)
    print("Check 2: Phase 2 retrieve() (scheme + attribute filter + score gate)")
    print("=" * 72)

    store = VectorStore(persist_dir=config.INDEX_DIR)
    if store.count() == 0:
        print(
            f"\nIndex empty at {config.INDEX_DIR}. "
            "Run: python -m src.ingest.index\n"
            "Skipping Check 2."
        )
        index_pass = 0
        index_total = 0
    else:
        print(f"Index vectors: {store.count()}")
        index_pass = 0
        index_total = len(CASES)
        for case in CASES:
            resolution = resolve(
                scheme_id=case.get("scheme_id"),
                attribute=case.get("attribute"),
                section=case.get("section"),
                query=case["question"],
            )
            hits = retrieve(case["question"], resolution, store=store)
            expected = case["expected_chunk_id"]
            top = hits[0] if hits else None
            ok = top is not None and top.get("chunk_id") == expected
            index_pass += int(ok)
            status = "PASS" if ok else "FAIL"
            print(f"\n[{status}] Q: {case['question']}")
            if top is None:
                print("  top hit:  (none — below threshold or no match)")
            else:
                print(
                    f"  top hit:  {top['chunk_id']}  "
                    f"(score={float(top['score']):.4f}, role={top.get('retrieval_role')})"
                )
                print(f"  text:     {top['text'][:100]}…")
            print(f"  expected: {expected}")

    print("\n" + "=" * 72)
    print(
        f"Summary: Check1 raw embeddings {raw_pass}/{len(CASES)}  |  "
        f"Check2 index retrieve {index_pass}/{index_total or len(CASES)}"
    )
    print("=" * 72)

    all_ok = raw_pass == len(CASES) and (
        index_total == 0 or index_pass == index_total
    )
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
