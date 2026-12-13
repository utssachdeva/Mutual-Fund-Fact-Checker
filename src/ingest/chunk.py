"""Build field-aware chunks from processed scheme JSON.

Deterministic templates only. Skips unavailable fields. No LLM.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src import config
from src.guardrails.logger import get_logger
from src.ingest.extract import UNAVAILABLE

logger = get_logger(__name__)

# Indexed attributes for the current corpus (implementation-plan Task 3).
INDEXED_ATTRIBUTES = (
    "expense_ratio",
    "exit_load",
    "min_sip",
    "riskometer",
    "benchmark",
    "category",
)

# Narrative backup sections indexed with attribute="narrative" for secondary retrieval.
# Allowlist only: duplicates and unreliable category_description stay in processed JSON
# but are not embedded (see implementation-plan Task 3 research).
NARRATIVE_SECTIONS = (
    "investment_objective",
    "tax_implication",
    "fund_managers",
    "stamp_duty",
)

CHUNKS_JSONL_NAME = "chunks.jsonl"
NARRATIVE_ATTRIBUTE = "narrative"


def _is_unavailable(value: Any) -> bool:
    return value is None or str(value).strip().lower() == UNAVAILABLE


def _normalize_exit_load_value(value: str) -> str:
    text = value.strip().rstrip(".")
    return text


def _factsheet_for_metadata(raw: Any) -> str | None:
    if _is_unavailable(raw):
        return None
    text = str(raw).strip()
    return text or None


def resolve_last_updated(record: dict[str, Any]) -> tuple[str, str]:
    """Return (YYYY-MM-DD, source) for chunk/manifest freshness."""
    page_date = record.get("page_last_updated")
    if isinstance(page_date, str) and page_date.strip():
        source = record.get("page_last_updated_source") or "page"
        return page_date.strip(), str(source)

    scraped_at = record.get("scraped_at")
    if isinstance(scraped_at, str) and scraped_at.strip():
        text = scraped_at.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.date().isoformat(), "scraped_at"
        except ValueError:
            date_part = scraped_at.strip()[:10]
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_part):
                return date_part, "scraped_at"

    today = datetime.now(timezone.utc).date().isoformat()
    return today, "ingest_run"


def build_chunk_text(attribute: str, record: dict[str, Any]) -> str | None:
    """Render deterministic chunk text, or None if the attribute should be skipped."""
    fields = record.get("fields") or {}
    scheme_name = record["scheme_name"]
    value = fields.get(attribute)

    if attribute == "min_sip":
        if _is_unavailable(value):
            return None
        min_investment = fields.get("min_investment")
        if not _is_unavailable(min_investment) and min_investment == value:
            return (
                f"{scheme_name}: minimum SIP is {value}; "
                f"minimum investment / lumpsum is {min_investment}."
            )
        if not _is_unavailable(min_investment) and min_investment != value:
            return (
                f"{scheme_name}: minimum SIP is {value}; "
                f"minimum investment / lumpsum is {min_investment}."
            )
        return f"{scheme_name}: minimum SIP is {value}."

    if _is_unavailable(value):
        return None

    if attribute == "expense_ratio":
        return f"{scheme_name}: expense ratio (TER) is {value}."

    if attribute == "exit_load":
        normalized = _normalize_exit_load_value(str(value))
        if re.match(r"^exit\s*load\b", normalized, re.I):
            return f"{scheme_name}: {normalized}."
        return f"{scheme_name}: exit load — {normalized}."

    if attribute == "riskometer":
        return f"{scheme_name}: riskometer / risk level is {value}."

    if attribute == "benchmark":
        return f"{scheme_name}: fund benchmark is {value}."

    if attribute == "category":
        return f"{scheme_name}: category is {value}."

    return None


def build_narrative_chunk_text(scheme_name: str, section: str, body: str) -> str:
    label = section.replace("_", " ")
    return f"{scheme_name} [{label}]: {body}"


def chunk_record(record: dict[str, Any]) -> list[dict[str, Any]]:
    """Build primary field chunks plus secondary narrative backup chunks."""
    fields = record.get("fields") or {}
    sections = record.get("sections") or {}
    last_updated, _source = resolve_last_updated(record)
    factsheet_url = _factsheet_for_metadata(fields.get("factsheet_url"))
    chunks: list[dict[str, Any]] = []

    for attribute in INDEXED_ATTRIBUTES:
        text = build_chunk_text(attribute, record)
        if text is None:
            continue
        raw_value = fields.get(attribute)
        if attribute == "min_sip" and _is_unavailable(raw_value):
            continue
        chunks.append(
            {
                "chunk_id": f"{record['scheme_id']}_{attribute}",
                "scheme_id": record["scheme_id"],
                "scheme_name": record["scheme_name"],
                "amc": record.get("amc") or "HDFC",
                "attribute": attribute,
                "section": None,
                "retrieval_role": "primary",
                "value": raw_value,
                "text": text,
                "source_url": record["source_url"],
                "factsheet_url": factsheet_url,
                "last_updated": last_updated,
                "scraped_at": record.get("scraped_at"),
            }
        )

    for section in NARRATIVE_SECTIONS:
        body = sections.get(section)
        if not isinstance(body, str) or not body.strip():
            continue
        text = build_narrative_chunk_text(record["scheme_name"], section, body.strip())
        chunks.append(
            {
                "chunk_id": f"{record['scheme_id']}_{NARRATIVE_ATTRIBUTE}_{section}",
                "scheme_id": record["scheme_id"],
                "scheme_name": record["scheme_name"],
                "amc": record.get("amc") or "HDFC",
                "attribute": NARRATIVE_ATTRIBUTE,
                "section": section,
                "retrieval_role": "secondary",
                "value": body.strip(),
                "text": text,
                "source_url": record["source_url"],
                "factsheet_url": factsheet_url,
                "last_updated": last_updated,
                "scraped_at": record.get("scraped_at"),
            }
        )
    return chunks


def load_processed(scheme_id: str) -> dict[str, Any]:
    path = config.PROCESSED_DIR / f"{scheme_id}.json"
    if not path.is_file():
        raise FileNotFoundError(
            f"Missing processed JSON for {scheme_id}: {path}. Run extract first."
        )
    return json.loads(path.read_text(encoding="utf-8"))


def write_scheme_chunks(scheme_id: str, chunks: list[dict[str, Any]]) -> Path:
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out_path = config.PROCESSED_DIR / f"{scheme_id}.chunks.json"
    out_path.write_text(
        json.dumps(chunks, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return out_path


def write_chunks_jsonl(all_chunks: list[dict[str, Any]]) -> Path:
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out_path = config.PROCESSED_DIR / CHUNKS_JSONL_NAME
    lines = [
        json.dumps(chunk, ensure_ascii=False) for chunk in all_chunks
    ]
    out_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return out_path


def chunk_scheme(scheme_id: str) -> list[dict[str, Any]]:
    record = load_processed(scheme_id)
    chunks = chunk_record(record)
    path = write_scheme_chunks(scheme_id, chunks)
    logger.info(
        "Chunked %s → %s (%s chunks)",
        scheme_id,
        path.relative_to(config.ROOT),
        len(chunks),
    )
    return chunks


FORBIDDEN_SECONDARY_SECTIONS = frozenset(
    {
        "exit_load_detail",
        "minimum_investments_detail",
        "category_description",
    }
)


def validate_chunks(chunks: list[dict[str, Any]]) -> None:
    """Enforce Phase 1 Task 3 hard rules on the built corpus."""
    if not chunks:
        raise RuntimeError("No chunks produced")

    for chunk in chunks:
        for key in ("chunk_id", "scheme_id", "scheme_name", "attribute", "text", "source_url"):
            if not chunk.get(key):
                raise RuntimeError(f"Chunk missing required key {key}: {chunk.get('chunk_id')}")
        if chunk["scheme_name"] not in chunk["text"]:
            raise RuntimeError(
                f"Chunk text missing scheme_name for {chunk.get('chunk_id')}"
            )
        role = chunk.get("retrieval_role")
        if role == "primary":
            if chunk.get("section") is not None:
                raise RuntimeError(
                    f"Primary chunk must have section=null: {chunk.get('chunk_id')}"
                )
            if chunk["attribute"] not in INDEXED_ATTRIBUTES:
                raise RuntimeError(
                    f"Unexpected primary attribute: {chunk.get('chunk_id')}"
                )
        elif role == "secondary":
            if chunk.get("attribute") != NARRATIVE_ATTRIBUTE:
                raise RuntimeError(
                    f"Secondary chunk must use attribute=narrative: {chunk.get('chunk_id')}"
                )
            section = chunk.get("section")
            if section not in NARRATIVE_SECTIONS:
                raise RuntimeError(
                    f"Secondary section not allowlisted: {chunk.get('chunk_id')}"
                )
            if section in FORBIDDEN_SECONDARY_SECTIONS:
                raise RuntimeError(
                    f"Forbidden secondary section embedded: {chunk.get('chunk_id')}"
                )
        else:
            raise RuntimeError(
                f"Chunk missing retrieval_role primary|secondary: {chunk.get('chunk_id')}"
            )


def summarize_chunks(chunks: list[dict[str, Any]]) -> dict[str, int]:
    primary = sum(1 for c in chunks if c.get("retrieval_role") == "primary")
    secondary = sum(1 for c in chunks if c.get("retrieval_role") == "secondary")
    return {
        "total": len(chunks),
        "primary": primary,
        "secondary": secondary,
    }


def chunk_all() -> list[dict[str, Any]]:
    """Chunk every allowlisted scheme. Raises if processed JSON is missing."""
    scheme_ids = config.scheme_ids()
    if not scheme_ids:
        raise RuntimeError("Manifest scheme allowlist is empty")

    all_chunks: list[dict[str, Any]] = []
    for scheme_id in scheme_ids:
        all_chunks.extend(chunk_scheme(scheme_id))

    validate_chunks(all_chunks)
    jsonl_path = write_chunks_jsonl(all_chunks)
    summary = summarize_chunks(all_chunks)
    logger.info(
        "Wrote %s chunks (%s primary, %s secondary) to %s",
        summary["total"],
        summary["primary"],
        summary["secondary"],
        jsonl_path.relative_to(config.ROOT),
    )
    return all_chunks


def main() -> None:
    chunks = chunk_all()
    summary = summarize_chunks(chunks)
    print(
        f"Built {summary['total']} chunk(s) "
        f"({summary['primary']} primary, {summary['secondary']} secondary)"
    )
    by_scheme: dict[str, int] = {}
    for chunk in chunks:
        by_scheme[chunk["scheme_id"]] = by_scheme.get(chunk["scheme_id"], 0) + 1
    for scheme_id, count in by_scheme.items():
        print(f"  - {scheme_id}: {count}")


if __name__ == "__main__":
    main()
