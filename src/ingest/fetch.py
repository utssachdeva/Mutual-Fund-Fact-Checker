"""Fetch / snapshot Groww scheme pages into data/raw/<scheme_id>/."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src import config
from src.guardrails.logger import get_logger

logger = get_logger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (compatible; MutualFundFAQBot/0.1; +educational; facts-only)"
)
REQUEST_TIMEOUT_SECONDS = 45.0
PAGE_FILENAME = "page.html"
META_FILENAME = "meta.json"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z"
    )


def scheme_raw_dir(scheme_id: str) -> Path:
    return config.RAW_DIR / scheme_id


def fetch_scheme(
    scheme: dict[str, str],
    *,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Download one allowlisted scheme page and write the raw snapshot.

    Writes:
      data/raw/<scheme_id>/page.html
      data/raw/<scheme_id>/meta.json  (includes scraped_at)
    """
    scheme_id = scheme["scheme_id"]
    source_url = scheme["source_url"]
    scraped_at = _utc_now_iso()
    out_dir = scheme_raw_dir(scheme_id)
    out_dir.mkdir(parents=True, exist_ok=True)

    owns_client = client is None
    if owns_client:
        client = httpx.Client(
            headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
            follow_redirects=True,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )

    assert client is not None
    try:
        logger.info("Fetching %s from %s", scheme_id, source_url)
        response = client.get(source_url)
        response.raise_for_status()
        html = response.text
        if not html.strip():
            raise ValueError(f"Empty HTML body for {scheme_id}")

        page_path = out_dir / PAGE_FILENAME
        page_path.write_text(html, encoding="utf-8")

        meta = {
            "scheme_id": scheme_id,
            "scheme_name": scheme.get("scheme_name"),
            "source_url": source_url,
            "scraped_at": scraped_at,
            "http_status": response.status_code,
            "content_type": response.headers.get("content-type"),
            "final_url": str(response.url),
            "bytes": len(html.encode("utf-8")),
            "page_path": str(page_path.relative_to(config.ROOT)).replace("\\", "/"),
        }
        (out_dir / META_FILENAME).write_text(
            json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        logger.info(
            "Saved snapshot for %s (%s bytes) at %s",
            scheme_id,
            meta["bytes"],
            scraped_at,
        )
        return meta
    finally:
        if owns_client:
            client.close()


def update_manifest_scraped_at(results: list[dict[str, Any]]) -> None:
    """Write scraped_at onto each matching scheme in data/manifest.json."""
    by_id = {row["scheme_id"]: row["scraped_at"] for row in results}
    manifest = config.load_manifest()
    for scheme in manifest.get("schemes", []):
        scheme_id = scheme["scheme_id"]
        if scheme_id in by_id:
            scheme["scraped_at"] = by_id[scheme_id]
    config.MANIFEST_PATH.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def fetch_all(*, update_manifest: bool = True) -> list[dict[str, Any]]:
    """Fetch every scheme on the allowlist. Raises if any download fails."""
    schemes = config.scheme_allowlist()
    if not schemes:
        raise RuntimeError("Manifest scheme allowlist is empty")

    results: list[dict[str, Any]] = []
    with httpx.Client(
        headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
        follow_redirects=True,
        timeout=REQUEST_TIMEOUT_SECONDS,
    ) as client:
        for scheme in schemes:
            results.append(fetch_scheme(scheme, client=client))

    if update_manifest:
        update_manifest_scraped_at(results)

    return results


def main() -> None:
    results = fetch_all()
    print(f"Fetched {len(results)} scheme page(s):")
    for row in results:
        print(
            f"  - {row['scheme_id']}: {row['bytes']} bytes @ {row['scraped_at']}"
        )


if __name__ == "__main__":
    main()
