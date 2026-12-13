"""Extract scheme fields from raw Groww HTML into data/processed/<scheme_id>.json.

Deterministic only: reads the saved snapshot and label/JSON fields on the page.
Never fills gaps from model memory. Missing labels become UNAVAILABLE.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from src import config
from src.guardrails.logger import get_logger
from src.ingest.fetch import META_FILENAME, PAGE_FILENAME, scheme_raw_dir

logger = get_logger(__name__)

UNAVAILABLE = "unavailable"

# Processed field keys written for every scheme (coverage checklist).
FIELD_KEYS = (
    "expense_ratio",
    "exit_load",
    "min_sip",
    "min_investment",
    "lock_in",
    "riskometer",
    "benchmark",
    "category",
    "factsheet_url",
    "statements",
)

_MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}


def _present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    return True


def _or_unavailable(value: Any) -> str:
    if not _present(value):
        return UNAVAILABLE
    if isinstance(value, str):
        return value.strip()
    return str(value)


def _format_rupees(amount: Any) -> str | None:
    if amount is None or amount == "":
        return None
    try:
        number = int(float(amount))
    except (TypeError, ValueError):
        text = str(amount).strip()
        return text or None
    return f"₹{number}"


def _format_expense_ratio(raw: Any) -> str | None:
    if not _present(raw):
        return None
    text = str(raw).strip()
    if text.endswith("%"):
        return text
    try:
        float(text)
    except ValueError:
        return text
    return f"{text}%"


def _format_lock_in(lock_in: Any) -> str | None:
    """Return a lock-in string only when the page states a duration."""
    if not isinstance(lock_in, dict):
        if isinstance(lock_in, str) and lock_in.strip():
            return lock_in.strip()
        return None

    parts: list[str] = []
    for key, label in (("years", "year"), ("months", "month"), ("days", "day")):
        value = lock_in.get(key)
        if value is None or value == "":
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number <= 0:
            continue
        unit = label if number == 1 else f"{label}s"
        parts.append(f"{number} {unit}")
    if not parts:
        return None
    return ", ".join(parts)


def _looks_like_factsheet(url: str | None) -> bool:
    if not url or not isinstance(url, str):
        return False
    lowered = url.strip().lower()
    if not lowered.startswith("http"):
        return False
    path = urlparse(lowered).path
    if path.endswith(".pdf"):
        return True
    return "factsheet" in lowered or "fact-sheet" in lowered


def _pick_factsheet_url(mf: dict[str, Any]) -> str | None:
    for key in ("brochure_link", "scheme_info_link"):
        candidate = mf.get(key)
        if _looks_like_factsheet(candidate):
            return str(candidate).strip()
    return None


def _parse_nav_date(raw: Any) -> str | None:
    """Parse Groww nav_date values like '01-Dec-2026' into YYYY-MM-DD."""
    if not _present(raw):
        return None
    text = str(raw).strip()
    for fmt in ("%d-%b-%Y", "%d-%B-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    match = re.fullmatch(
        r"(\d{1,2})[-\s]([A-Za-z]+)[-\s](\d{4})", text
    )
    if match:
        day, month_name, year = match.groups()
        month = _MONTHS.get(month_name.lower())
        if month:
            try:
                return datetime(int(year), month, int(day)).date().isoformat()
            except ValueError:
                return None
    return None


def _riskometer_from_html(soup: BeautifulSoup) -> str | None:
    for span in soup.select("span.bodySmallHeavy"):
        text = " ".join(span.get_text(" ", strip=True).split())
        if re.search(r"\bRisk\b", text, re.I):
            return text
    # Fallback: narrative sentence on the page.
    body_text = soup.get_text(" ", strip=True)
    match = re.search(
        r"is rated\s+([A-Za-z ]+?)\s+risk\b", body_text, re.I
    )
    if match:
        level = match.group(1).strip()
        if level:
            return f"{level} Risk"
    return None


def _label_value_from_table(soup: BeautifulSoup, labels: tuple[str, ...]) -> str | None:
    """Find a value cell next to a known label in rendered HTML tables/rows."""
    for node in soup.find_all(string=True):
        label_text = " ".join(str(node).split())
        if not label_text:
            continue
        for label in labels:
            if label_text.lower() == label.lower():
                parent = getattr(node, "parent", None)
                if parent is None:
                    continue
                # Prefer sibling value in the same row container.
                row = parent.find_parent(["tr", "div", "li"])
                if row is None:
                    continue
                texts = [
                    " ".join(t.split())
                    for t in row.stripped_strings
                    if " ".join(t.split())
                ]
                if len(texts) >= 2 and texts[0].lower() == label.lower():
                    return texts[1]
    return None


def _statements_from_html(soup: BeautifulSoup) -> str | None:
    """Capture statement / capital-gains *download* steps only when present."""
    text = " ".join(soup.get_text(" ", strip=True).split())
    # Require download/how-to language; plain tax definitions do not count.
    patterns = (
        r"(?:how to|steps to|to)\s+download.{0,80}(?:capital gains?|account statement|CAS)\b.{0,200}",
        r"(?:capital gains?|account statement|CAS).{0,40}download.{0,200}",
        r"download.{0,40}(?:capital gains?|account statement|CAS).{0,200}",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            snippet = " ".join(match.group(0).split())
            return snippet[:500]
    return None


def _load_next_mf_data(soup: BeautifulSoup) -> dict[str, Any] | None:
    script = soup.find("script", id="__NEXT_DATA__")
    if script is None or not script.string:
        return None
    try:
        payload = json.loads(script.string)
    except json.JSONDecodeError:
        logger.warning("Invalid __NEXT_DATA__ JSON; falling back to HTML labels")
        return None
    mf = (
        payload.get("props", {})
        .get("pageProps", {})
        .get("mfServerSideData")
    )
    return mf if isinstance(mf, dict) else None


def _load_raw_meta(scheme_id: str) -> dict[str, Any]:
    meta_path = scheme_raw_dir(scheme_id) / META_FILENAME
    if not meta_path.is_file():
        return {}
    return json.loads(meta_path.read_text(encoding="utf-8"))


def _clean_text(value: Any, *, limit: int = 1200) -> str | None:
    if not _present(value):
        return None
    text = " ".join(str(value).split())
    if not text:
        return None
    return text[:limit]


def _heading_section_body(soup: BeautifulSoup, titles: tuple[str, ...]) -> str | None:
    """Return body text under the first matching h2/h3/h4 heading."""
    wanted = {title.casefold() for title in titles}
    for heading in soup.find_all(["h2", "h3", "h4"]):
        title = " ".join(heading.get_text(" ", strip=True).split())
        if title.casefold() not in wanted:
            continue
        parent = heading.parent
        if parent is None:
            continue
        body = " ".join(parent.get_text(" ", strip=True).split())
        if body.casefold().startswith(title.casefold()):
            body = body[len(title) :].strip(" :-–—")
        body = _clean_text(body)
        if body:
            return body
    return None


def _fund_managers_text(mf: dict[str, Any], soup: BeautifulSoup) -> str | None:
    details = mf.get("fund_manager_details")
    parts: list[str] = []
    if isinstance(details, list):
        for item in details:
            if not isinstance(item, dict):
                continue
            name = (
                item.get("person_name")
                or item.get("name")
                or item.get("fund_manager_name")
            )
            if not name:
                continue
            tenure = (
                item.get("tenure")
                or item.get("date_from")
                or item.get("from_date")
                or item.get("period")
            )
            education = item.get("education")
            experience = item.get("experience")
            bit = str(name).strip()
            if tenure:
                bit += f" (since {_clean_text(tenure, limit=80)})"
            extras = [
                _clean_text(education, limit=200),
                _clean_text(experience, limit=300),
            ]
            extras = [e for e in extras if e]
            if extras:
                bit += ": " + " ".join(extras)
            parts.append(bit)
    if parts:
        return _clean_text("; ".join(parts), limit=1500)

    single = mf.get("fund_manager")
    if _present(single):
        return _clean_text(f"Fund manager: {single}")

    return _heading_section_body(soup, ("Fund management",))


def _current_fund_manager_names(mf: dict[str, Any]) -> str | None:
    details = mf.get("fund_manager_details")
    names: list[str] = []
    if isinstance(details, list):
        for item in details:
            if not isinstance(item, dict):
                continue
            name = item.get("person_name") or item.get("name")
            if name and str(name).strip():
                names.append(str(name).strip())
    if names:
        # Preserve order, drop duplicates.
        seen: set[str] = set()
        ordered: list[str] = []
        for name in names:
            if name in seen:
                continue
            seen.add(name)
            ordered.append(name)
        return ", ".join(ordered)
    return _clean_text(mf.get("fund_manager"), limit=200)


def _extract_page_context(mf: dict[str, Any]) -> dict[str, Any]:
    """Safe non-performance page facts for backup / debugging.

    Deliberately omits returns, NAV series, rankings, and AUM trends.
    """
    context: dict[str, Any] = {}
    mapping = {
        "fund_name": mf.get("fund_name"),
        "plan_type": mf.get("plan_type"),
        "scheme_type": mf.get("scheme_type"),
        "fund_house": mf.get("fund_house"),
        "launch_date": mf.get("launch_date"),
        "stamp_duty": mf.get("stamp_duty"),
        "isin": mf.get("isin"),
        "groww_scheme_code": mf.get("groww_scheme_code"),
    }
    for key, value in mapping.items():
        cleaned = _clean_text(value, limit=200)
        if cleaned:
            context[key] = cleaned
    managers = _current_fund_manager_names(mf)
    if managers:
        context["fund_manager"] = managers
    return context


def _extract_sections(soup: BeautifulSoup, mf: dict[str, Any]) -> dict[str, str]:
    """Curated narrative backup text from the page (no returns/performance)."""
    sections: dict[str, str] = {}

    objective = _clean_text(mf.get("description")) or _heading_section_body(
        soup, ("Investment Objective", "Investment objective")
    )
    if objective:
        sections["investment_objective"] = objective

    category_info = mf.get("category_info") if isinstance(mf.get("category_info"), dict) else {}
    category_desc = _clean_text(category_info.get("description"))
    if category_desc:
        sections["category_description"] = category_desc

    tax = _clean_text(category_info.get("tax_impact")) or _heading_section_body(
        soup, ("Tax implication", "Tax Implication")
    )
    if tax:
        sections["tax_implication"] = tax

    stamp = _clean_text(mf.get("stamp_duty"))
    if stamp:
        if not stamp.lower().startswith("stamp"):
            stamp = f"Stamp duty on investment: {stamp}"
        sections["stamp_duty"] = stamp
    else:
        stamp_dom = _heading_section_body(
            soup, ("Exit load, stamp duty and tax",)
        )
        if stamp_dom and "stamp" in stamp_dom.lower():
            sections["stamp_duty"] = stamp_dom

    managers = _fund_managers_text(mf, soup)
    if managers:
        sections["fund_managers"] = managers

    exit_detail = _clean_text(mf.get("exit_load")) or _heading_section_body(
        soup, ("Exit load", "Exit Load")
    )
    if exit_detail:
        sections["exit_load_detail"] = exit_detail

    min_invest = _heading_section_body(soup, ("Minimum investments",))
    if min_invest:
        sections["minimum_investments_detail"] = min_invest

    return sections


def extract_fields_from_html(html: str) -> dict[str, Any]:
    """Parse one Groww scheme HTML page into normalized field values."""
    soup = BeautifulSoup(html, "html.parser")
    mf = _load_next_mf_data(soup) or {}

    expense_ratio = _format_expense_ratio(mf.get("expense_ratio"))
    if expense_ratio is None:
        expense_ratio = _label_value_from_table(
            soup, ("Expense ratio", "Expense Ratio")
        )

    exit_load = mf.get("exit_load")
    if not _present(exit_load):
        exit_load = _label_value_from_table(soup, ("Exit load", "Exit Load"))

    min_sip = _format_rupees(mf.get("min_sip_investment"))
    if min_sip is None:
        min_sip = _label_value_from_table(
            soup, ("Min. for SIP", "Minimum SIP", "Min SIP")
        )

    min_investment = _format_rupees(mf.get("min_investment_amount"))
    if min_investment is None:
        min_investment = _label_value_from_table(
            soup,
            (
                "Min. for 1st investment",
                "Minimum investment",
                "Min Investment",
            ),
        )

    lock_in = _format_lock_in(mf.get("lock_in"))
    if lock_in is None:
        lock_in = _label_value_from_table(soup, ("Lock-in", "Lock in", "Lockin"))

    riskometer = _riskometer_from_html(soup)

    benchmark = mf.get("benchmark_name") or mf.get("benchmark")
    if not _present(benchmark):
        benchmark = _label_value_from_table(
            soup, ("Fund benchmark", "Benchmark")
        )

    category_parts = [
        part
        for part in (mf.get("category"), mf.get("sub_category"))
        if _present(part)
    ]
    category = " - ".join(category_parts) if category_parts else None
    if category is None:
        category = _label_value_from_table(soup, ("Category", "Sub category"))

    factsheet_url = _pick_factsheet_url(mf)
    statements = _statements_from_html(soup)
    page_last_updated = _parse_nav_date(mf.get("nav_date"))
    sections = _extract_sections(soup, mf)
    page_context = _extract_page_context(mf)

    fields = {
        "expense_ratio": _or_unavailable(expense_ratio),
        "exit_load": _or_unavailable(exit_load),
        "min_sip": _or_unavailable(min_sip),
        "min_investment": _or_unavailable(min_investment),
        "lock_in": _or_unavailable(lock_in),
        "riskometer": _or_unavailable(riskometer),
        "benchmark": _or_unavailable(benchmark),
        "category": _or_unavailable(category),
        "factsheet_url": _or_unavailable(factsheet_url),
        "statements": _or_unavailable(statements),
    }

    return {
        "scheme_name_from_page": mf.get("scheme_name"),
        "amc": mf.get("amc") or "HDFC",
        "page_last_updated": page_last_updated,
        "page_last_updated_source": "nav_date" if page_last_updated else None,
        "fields": fields,
        "sections": sections,
        "page_context": page_context,
    }


def extract_scheme(scheme: dict[str, str]) -> dict[str, Any]:
    """Extract one allowlisted scheme from its raw snapshot."""
    scheme_id = scheme["scheme_id"]
    page_path = scheme_raw_dir(scheme_id) / PAGE_FILENAME
    if not page_path.is_file():
        raise FileNotFoundError(
            f"Missing raw snapshot for {scheme_id}: {page_path}. Run fetch first."
        )

    html = page_path.read_text(encoding="utf-8")
    meta = _load_raw_meta(scheme_id)
    parsed = extract_fields_from_html(html)

    raw_rel = str(
        (scheme_raw_dir(scheme_id) / PAGE_FILENAME).relative_to(config.ROOT)
    ).replace("\\", "/")

    record = {
        "scheme_id": scheme_id,
        "scheme_name": scheme.get("scheme_name")
        or parsed.get("scheme_name_from_page")
        or scheme_id,
        "amc": parsed.get("amc") or "HDFC",
        "source_url": scheme["source_url"],
        "scraped_at": meta.get("scraped_at"),
        "page_last_updated": parsed.get("page_last_updated"),
        "page_last_updated_source": parsed.get("page_last_updated_source"),
        "raw_html_path": raw_rel,
        "fields": parsed["fields"],
        "sections": parsed.get("sections") or {},
        "page_context": parsed.get("page_context") or {},
    }
    return record


def write_processed(record: dict[str, Any]) -> Path:
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out_path = config.PROCESSED_DIR / f"{record['scheme_id']}.json"
    out_path.write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return out_path


def extract_all() -> list[dict[str, Any]]:
    """Extract every allowlisted scheme. Raises if a raw page is missing."""
    schemes = config.scheme_allowlist()
    if not schemes:
        raise RuntimeError("Manifest scheme allowlist is empty")

    results: list[dict[str, Any]] = []
    for scheme in schemes:
        record = extract_scheme(scheme)
        path = write_processed(record)
        present = sum(
            1 for key in FIELD_KEYS if record["fields"].get(key) != UNAVAILABLE
        )
        section_count = len(record.get("sections") or {})
        logger.info(
            "Extracted %s → %s (%s/%s fields present, %s narrative sections)",
            record["scheme_id"],
            path.relative_to(config.ROOT),
            present,
            len(FIELD_KEYS),
            section_count,
        )
        results.append(record)
    return results


def coverage_rows(records: list[dict[str, Any]]) -> list[dict[str, str]]:
    rows = []
    for record in records:
        row = {"scheme_id": record["scheme_id"]}
        for key in FIELD_KEYS:
            value = record["fields"].get(key, UNAVAILABLE)
            row[key] = "present" if value != UNAVAILABLE else UNAVAILABLE
        rows.append(row)
    return rows


def main() -> None:
    records = extract_all()
    print(f"Extracted {len(records)} scheme(s) → {config.PROCESSED_DIR}")
    header = ["scheme_id", *FIELD_KEYS]
    print(" | ".join(header))
    for row in coverage_rows(records):
        print(" | ".join(row[col] for col in header))


if __name__ == "__main__":
    main()
