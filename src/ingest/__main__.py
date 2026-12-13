"""Ingest entrypoint: fetch → extract → chunk → update manifest.

Usage:
  python -m src.ingest
  python -m src.ingest --skip-fetch

Index / embed separately (Phase 2):
  python -m src.ingest.index
  python -m src.ingest.index --smoke
"""

from __future__ import annotations

import argparse

from src.guardrails.logger import get_logger
from src.ingest.chunk import chunk_all, summarize_chunks
from src.ingest.extract import extract_all
from src.ingest.fetch import fetch_all
from src.ingest.manifest import print_coverage_table, update_manifest_from_processed

logger = get_logger(__name__)


def run_ingest(*, skip_fetch: bool = False) -> None:
    """Run the offline corpus pipeline end to end."""
    if skip_fetch:
        logger.info("Skipping fetch; using existing data/raw snapshots")
        print("==> Fetch / snapshot (skipped)")
    else:
        print("==> Fetch / snapshot")
        fetch_results = fetch_all()
        print(f"Fetched {len(fetch_results)} scheme page(s)")

    print("==> Extract")
    records = extract_all()
    print(f"Extracted {len(records)} scheme(s)")
    for record in records:
        sections = record.get("sections") or {}
        print(
            f"  - {record['scheme_id']}: "
            f"{len(sections)} sections, raw={record.get('raw_html_path')}"
        )

    print("==> Chunk")
    chunks = chunk_all()
    summary = summarize_chunks(chunks)
    print(
        f"Built {summary['total']} chunk(s) "
        f"({summary['primary']} primary, {summary['secondary']} secondary)"
    )

    print("==> Manifest")
    manifest = update_manifest_from_processed(records)
    print_coverage_table(manifest)
    print(
        "Phase 1 ingest complete: "
        f"{summary['total']} indexable chunks "
        f"({summary['primary']} primary + {summary['secondary']} secondary)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Mutual Fund FAQ offline ingest")
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Reuse existing data/raw snapshots instead of re-downloading",
    )
    args = parser.parse_args()
    run_ingest(skip_fetch=args.skip_fetch)


if __name__ == "__main__":
    main()