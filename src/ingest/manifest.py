"""Update data/manifest.json from processed scheme records."""

from __future__ import annotations

import json
from typing import Any

from src import config
from src.guardrails.logger import get_logger
from src.ingest.chunk import resolve_last_updated
from src.ingest.extract import UNAVAILABLE

logger = get_logger(__name__)

# Keys stored under each scheme's field_coverage in the seed manifest.
COVERAGE_KEYS = (
    "expense_ratio",
    "exit_load",
    "min_sip",
    "min_investment",
    "lock_in",
    "riskometer",
    "benchmark",
    "category",
    "statements",
)


def _coverage_status(value: Any) -> str:
    if value is None or str(value).strip().lower() == UNAVAILABLE:
        return UNAVAILABLE
    return "present"


def _factsheet_url(fields: dict[str, Any]) -> str | None:
    raw = fields.get("factsheet_url")
    if raw is None or str(raw).strip().lower() == UNAVAILABLE:
        return None
    text = str(raw).strip()
    return text or None


def load_processed_records() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for scheme_id in config.scheme_ids():
        path = config.PROCESSED_DIR / f"{scheme_id}.json"
        if not path.is_file():
            raise FileNotFoundError(
                f"Missing processed JSON for {scheme_id}: {path}. Run extract first."
            )
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


def update_manifest_from_processed(
    records: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Write field coverage, factsheet URL, source URL, and last_updated."""
    if records is None:
        records = load_processed_records()
    by_id = {record["scheme_id"]: record for record in records}

    manifest = config.load_manifest()
    for scheme in manifest.get("schemes", []):
        scheme_id = scheme["scheme_id"]
        record = by_id.get(scheme_id)
        if record is None:
            logger.warning("No processed record for manifest scheme %s", scheme_id)
            continue

        fields = record.get("fields") or {}
        last_updated, last_updated_source = resolve_last_updated(record)

        scheme["scheme_name"] = record.get("scheme_name") or scheme.get("scheme_name")
        scheme["source_url"] = record.get("source_url") or scheme.get("source_url")
        scheme["factsheet_url"] = _factsheet_url(fields)
        scheme["last_updated"] = last_updated
        scheme["last_updated_source"] = last_updated_source
        if record.get("scraped_at"):
            scheme["scraped_at"] = record["scraped_at"]

        coverage = scheme.setdefault("field_coverage", {})
        for key in COVERAGE_KEYS:
            coverage[key] = _coverage_status(fields.get(key))

    config.MANIFEST_PATH.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    logger.info("Updated manifest at %s", config.MANIFEST_PATH.relative_to(config.ROOT))
    return manifest


def coverage_table(manifest: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Rows for the ingest coverage printout."""
    if manifest is None:
        manifest = config.load_manifest()
    rows: list[dict[str, str]] = []
    for scheme in manifest.get("schemes", []):
        row = {"scheme_id": scheme["scheme_id"]}
        coverage = scheme.get("field_coverage") or {}
        for key in COVERAGE_KEYS:
            row[key] = coverage.get(key) or UNAVAILABLE
        factsheet = scheme.get("factsheet_url")
        row["factsheet_url"] = "present" if factsheet else UNAVAILABLE
        row["last_updated"] = scheme.get("last_updated") or UNAVAILABLE
        row["last_updated_source"] = scheme.get("last_updated_source") or UNAVAILABLE
        rows.append(row)
    return rows


def print_coverage_table(manifest: dict[str, Any] | None = None) -> None:
    rows = coverage_table(manifest)
    headers = [
        "scheme_id",
        *COVERAGE_KEYS,
        "factsheet_url",
        "last_updated",
        "last_updated_source",
    ]
    print("Coverage table (present vs unavailable):")
    print(" | ".join(headers))
    for row in rows:
        print(" | ".join(str(row.get(h, UNAVAILABLE)) for h in headers))


def main() -> None:
    manifest = update_manifest_from_processed()
    print_coverage_table(manifest)


if __name__ == "__main__":
    main()
