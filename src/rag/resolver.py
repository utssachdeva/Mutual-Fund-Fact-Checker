"""Scheme / attribute resolver → metadata filter for the retriever.

Classifier JSON is the primary input. Keyword aliases only backfill a null
scheme_id. Unknown schemes do not open a corpus-wide search.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from src import config
from src.ingest.chunk import INDEXED_ATTRIBUTES, NARRATIVE_SECTIONS

RetrievalMode = Literal["primary", "multi_primary", "secondary", "scheme_only", "none"]

PRIMARY_ATTRIBUTES = frozenset(INDEXED_ATTRIBUTES)
SECONDARY_SECTIONS = frozenset(NARRATIVE_SECTIONS)
NARRATIVE_ATTRIBUTE = "narrative"

# Longer / more specific aliases first so "multi cap" wins over bare "cap".
_SCHEME_ALIASES: tuple[tuple[str, str], ...] = (
    ("silver etf fof", "hdfc-silver-etf-fof-direct-growth"),
    ("silver etf", "hdfc-silver-etf-fof-direct-growth"),
    ("silver", "hdfc-silver-etf-fof-direct-growth"),
    ("multi cap", "hdfc-multi-cap-fund-direct-growth"),
    ("multicap", "hdfc-multi-cap-fund-direct-growth"),
    ("large cap", "hdfc-large-cap-fund-direct-growth"),
    ("largecap", "hdfc-large-cap-fund-direct-growth"),
    ("mid cap", "hdfc-mid-cap-fund-direct-growth"),
    ("midcap", "hdfc-mid-cap-fund-direct-growth"),
    ("small cap", "hdfc-small-cap-fund-direct-growth"),
    ("smallcap", "hdfc-small-cap-fund-direct-growth"),
)

_SECTION_ALIASES: tuple[tuple[str, str], ...] = (
    ("investment objective", "investment_objective"),
    ("fund objective", "investment_objective"),
    ("objective", "investment_objective"),
    ("investment goal", "investment_objective"),
    ("tax implication", "tax_implication"),
    ("taxation", "tax_implication"),
    ("capital gains tax", "tax_implication"),
    ("stcg", "tax_implication"),
    ("ltcg", "tax_implication"),
    ("tax", "tax_implication"),
    ("fund managers", "fund_managers"),
    ("fund manager", "fund_managers"),
    ("fund management", "fund_managers"),
    ("managed by", "fund_managers"),
    ("manages", "fund_managers"),
    ("manager", "fund_managers"),
    ("stamp duty", "stamp_duty"),
    ("stamp", "stamp_duty"),
)

_ATTR_ALIASES: tuple[tuple[str, str], ...] = (
    ("expense ratio", "expense_ratio"),
    ("expense", "expense_ratio"),
    ("ter", "expense_ratio"),
    ("exit load", "exit_load"),
    ("exitload", "exit_load"),
    ("minimum sip", "min_sip"),
    ("min sip", "min_sip"),
    ("minimum investment", "min_sip"),
    ("lumpsum", "min_sip"),
    ("lump sum", "min_sip"),
    ("riskometer", "riskometer"),
    ("risk level", "riskometer"),
    ("risk", "riskometer"),
    ("benchmark", "benchmark"),
    ("category", "category"),
    ("lock in", "lock_in"),
    ("lock-in", "lock_in"),
    ("statement", "statements"),
)


@dataclass(frozen=True)
class Resolution:
    """Filter + mode handed to the retriever."""

    scheme_id: str | None
    attribute: str | None
    section: str | None
    retrieval_role: str | None
    mode: RetrievalMode
    reason: str
    insufficient_context: bool = False
    attributes: tuple[str, ...] = ()

    def as_filter(self) -> dict[str, str | None]:
        return {
            "scheme_id": self.scheme_id,
            "attribute": self.attribute,
            "section": self.section,
            "retrieval_role": self.retrieval_role,
        }


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().strip())


def _contains_alias(normalized: str, alias: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", normalized))


def alias_scheme_id(query: str | None) -> str | None:
    if not query:
        return None
    normalized = _normalize(query)
    for alias, scheme_id in _SCHEME_ALIASES:
        if alias in normalized:
            return scheme_id
    return None


def alias_attributes(query: str | None) -> tuple[str, ...]:
    """Return all distinct attributes mentioned in `query` (deduplicated, ordered)."""
    if not query:
        return ()
    normalized = _normalize(query)
    found: list[str] = []
    for alias, attribute in _ATTR_ALIASES:
        if _contains_alias(normalized, alias) and attribute not in found:
            found.append(attribute)
    return tuple(found)


def alias_attribute(query: str | None) -> str | None:
    attrs = alias_attributes(query)
    return attrs[0] if attrs else None


def alias_section(query: str | None) -> str | None:
    if not query:
        return None
    normalized = _normalize(query)
    for alias, section in _SECTION_ALIASES:
        if alias in normalized:
            return section
    return None


def _known_scheme_ids() -> set[str]:
    return set(config.scheme_ids())


def resolve(
    *,
    scheme_id: str | None = None,
    attribute: str | None = None,
    section: str | None = None,
    query: str | None = None,
) -> Resolution:
    """Map classifier fields (+ optional query aliases) onto a retrieval filter."""
    known = _known_scheme_ids()
    reasons: list[str] = []

    resolved_scheme = (scheme_id or "").strip() or None
    if resolved_scheme is None:
        aliased = alias_scheme_id(query)
        if aliased:
            resolved_scheme = aliased
            reasons.append("scheme_id from query alias")
    elif resolved_scheme not in known:
        return Resolution(
            scheme_id=None,
            attribute=None,
            section=None,
            retrieval_role=None,
            mode="none",
            reason=f"unknown scheme_id: {resolved_scheme}",
            insufficient_context=True,
        )

    if resolved_scheme is None:
        return Resolution(
            scheme_id=None,
            attribute=None,
            section=None,
            retrieval_role=None,
            mode="none",
            reason="scheme_id unresolved; refusing corpus-wide search",
            insufficient_context=True,
        )

    resolved_attr = (attribute or "").strip() or None
    query_attrs = alias_attributes(query)

    # Combine classifier attribute with any additional attributes asked in the same query.
    combined_attrs: list[str] = []
    if resolved_attr and resolved_attr != NARRATIVE_ATTRIBUTE:
        combined_attrs.append(resolved_attr)
    for attr in query_attrs:
        if attr not in combined_attrs:
            combined_attrs.append(attr)

    if len(combined_attrs) >= 2:
        reasons.append(f"multi-attribute query ({', '.join(combined_attrs)})")
        return Resolution(
            scheme_id=resolved_scheme,
            attribute=None,
            attributes=tuple(combined_attrs),
            section=None,
            retrieval_role="primary",
            mode="multi_primary",
            reason="; ".join(reasons),
        )

    if resolved_attr is None and len(combined_attrs) == 1:
        resolved_attr = combined_attrs[0]
        reasons.append("attribute from query alias")

    resolved_section = (section or "").strip() or None
    if resolved_section is None and (
        resolved_attr in (None, NARRATIVE_ATTRIBUTE)
    ):
        aliased_section = alias_section(query)
        if aliased_section:
            resolved_section = aliased_section
            reasons.append("section from query alias")

    # Primary classifier attributes (including unavailable ones like lock_in).
    if resolved_attr in PRIMARY_ATTRIBUTES:
        return Resolution(
            scheme_id=resolved_scheme,
            attribute=resolved_attr,
            attributes=(resolved_attr,),
            section=None,
            retrieval_role="primary",
            mode="primary",
            reason="; ".join(reasons) or "primary attribute filter",
        )

    # Classifier enum attrs that are not embedded while unavailable on this corpus.
    if resolved_attr in {"lock_in", "statements"}:
        return Resolution(
            scheme_id=resolved_scheme,
            attribute=resolved_attr,
            attributes=(resolved_attr,),
            section=None,
            retrieval_role="primary",
            mode="primary",
            reason="attribute not indexed while unavailable",
        )

    if resolved_attr == NARRATIVE_ATTRIBUTE or resolved_section in SECONDARY_SECTIONS:
        section_key = resolved_section if resolved_section in SECONDARY_SECTIONS else None
        return Resolution(
            scheme_id=resolved_scheme,
            attribute=NARRATIVE_ATTRIBUTE,
            section=section_key,
            retrieval_role="secondary",
            mode="secondary",
            reason="; ".join(reasons) or "secondary narrative filter",
        )

    if resolved_attr is None and resolved_section is None:
        # Ladder step 4: scheme known, attribute unknown → scheme-scoped search.
        return Resolution(
            scheme_id=resolved_scheme,
            attribute=None,
            section=None,
            retrieval_role=None,
            mode="scheme_only",
            reason="; ".join(reasons + ["scheme-only filter; attribute unknown"]),
        )

    return Resolution(
        scheme_id=resolved_scheme,
        attribute=resolved_attr,
        section=resolved_section,
        retrieval_role=None,
        mode="none",
        reason=f"unsupported attribute/section: {resolved_attr}/{resolved_section}",
        insufficient_context=True,
    )


def resolution_from_classifier(payload: dict[str, Any], *, query: str | None = None) -> Resolution:
    """Convenience for Phase 3: accept the structured classifier JSON."""
    return resolve(
        scheme_id=payload.get("scheme_id"),
        attribute=payload.get("attribute"),
        section=payload.get("section"),
        query=query,
    )
