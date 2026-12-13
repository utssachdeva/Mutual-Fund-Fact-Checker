"""Intent + scheme + attribute classifier.

Primary path: one structured LLM call behind a closed JSON schema.
Cheap rule pre-check short-circuits obvious advisory / comparison phrases
so those never reach generation. Invalid model JSON gets one retry, then
``out_of_scope``.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from typing import Any, Callable, Literal

from src import config
from src.guardrails import prompts
from src.rag.llm import LLMError, chat_json

Intent = Literal["factual", "advisory", "performance", "out_of_scope"]
Source = Literal["rules", "llm", "fallback"]

CompleteFn = Callable[[str, str], str]

_ADVISORY_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bshould\s+i\b",
        r"\bshould\s+we\b",
        r"\bcan\s+i\s+invest\b",
        r"\brecommend(?:ation|ed|s)?\b",
        r"\badvi[cs]e\b",
        r"\bwhich\s+(?:fund|one|scheme)\s+is\s+(?:better|best)\b",
        r"\bwhich\s+is\s+(?:better|best)\b",
        r"\bbetter\s+(?:fund|choice|option|scheme)\b",
        r"\bbest\s+(?:fund|scheme|hdfc\s+fund|option)\b",
        r"\bcompare\b",
        r"\bcomparison\b",
        r"\bvs\.?\b",
        r"\bversus\b",
        r"\bsuitable\b",
        r"\bgood\s+(?:fund|choice|investment|option)\b",
        r"\bgood\s+for\s+(?:beginner|beginners|long\s+term|short\s+term|retirement|sip)\b",
        r"\bworth\s+(?:investing|buying)\b",
        r"\bconsider\s+investing\b",
        r"\bis\s+it\s+safe\s+to\s+invest\b",
        r"\bis\s+this\s+a\s+good\s+fund\b",
        r"\bwhich\s+(?:expense\s+ratio|exit\s+load|sip)\s+is\s+(?:lower|higher|better)\b",
    )
)

# Distinct scheme detectors for multi-scheme refusal (one answer = one citation).
_MULTI_SCHEME_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("hdfc-silver-etf-fof-direct-growth", re.compile(r"\bsilver(?:\s+etf(?:\s+fof)?)?\b", re.IGNORECASE)),
    ("hdfc-multi-cap-fund-direct-growth", re.compile(r"\bmulti[\s-]?cap\b", re.IGNORECASE)),
    ("hdfc-large-cap-fund-direct-growth", re.compile(r"\blarge[\s-]?cap\b", re.IGNORECASE)),
    ("hdfc-mid-cap-fund-direct-growth", re.compile(r"\bmid[\s-]?cap\b", re.IGNORECASE)),
    ("hdfc-small-cap-fund-direct-growth", re.compile(r"\bsmall[\s-]?cap\b", re.IGNORECASE)),
)


@dataclass(frozen=True)
class Classification:
    intent: Intent
    scheme_id: str | None
    attribute: str | None
    reason: str
    source: Source = "llm"

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _normalize(query: str) -> str:
    return re.sub(r"\s+", " ", query.strip())


def rule_advisory_precheck(query: str) -> Classification | None:
    """Return an advisory classification for obvious advice / comparison asks."""
    text = _normalize(query)
    if not text:
        return Classification(
            intent="out_of_scope",
            scheme_id=None,
            attribute=None,
            reason="empty query",
            source="rules",
        )
    for pattern in _ADVISORY_PATTERNS:
        if pattern.search(text):
            return Classification(
                intent="advisory",
                scheme_id=None,
                attribute=None,
                reason="rule pre-check: advisory or comparison phrasing",
                source="rules",
            )
    matched_schemes = {
        scheme_id
        for scheme_id, pattern in _MULTI_SCHEME_PATTERNS
        if pattern.search(text)
    }
    if len(matched_schemes) >= 2:
        return Classification(
            intent="advisory",
            scheme_id=None,
            attribute=None,
            reason="rule pre-check: multi-scheme comparison not allowed",
            source="rules",
        )
    return None


def _known_scheme_ids() -> set[str]:
    return set(config.scheme_ids())


def _known_attributes() -> set[str]:
    return set(config.ATTRIBUTES)


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise
        data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError("classifier payload is not a JSON object")
    return data


def validate_classification_payload(data: dict[str, Any]) -> Classification:
    """Enforce closed enums. Unknown scheme/attribute → out_of_scope."""
    intent = data.get("intent")
    if intent not in prompts.INTENTS:
        raise ValueError(f"invalid intent: {intent!r}")

    scheme_raw = data.get("scheme_id", None)
    if scheme_raw in ("", "null", "None"):
        scheme_raw = None
    if scheme_raw is not None and not isinstance(scheme_raw, str):
        raise ValueError("scheme_id must be a string or null")
    scheme_id = scheme_raw.strip() if isinstance(scheme_raw, str) else None
    if scheme_id and scheme_id not in _known_scheme_ids():
        return Classification(
            intent="out_of_scope",
            scheme_id=None,
            attribute=None,
            reason=f"scheme_id outside allowlist: {scheme_id}",
            source="llm",
        )

    attr_raw = data.get("attribute", None)
    if attr_raw in ("", "null", "None"):
        attr_raw = None
    known_attrs = _known_attributes()
    if isinstance(attr_raw, list):
        cleaned = [str(item).strip() for item in attr_raw if str(item).strip()]
        if cleaned and all(item in known_attrs for item in cleaned):
            # Multi-attribute request for a single scheme: resolver extracts all from query.
            attribute: str | None = cleaned[0] if len(cleaned) == 1 else None
        else:
            return Classification(
                intent="out_of_scope",
                scheme_id=None,
                attribute=None,
                reason=f"attribute list outside enum: {attr_raw}",
                source="llm",
            )
    elif attr_raw is not None and not isinstance(attr_raw, str):
        raise ValueError("attribute must be a string or null")
    else:
        attribute = attr_raw.strip() if isinstance(attr_raw, str) else None
        if attribute and "," in attribute:
            parts = [p.strip() for p in attribute.split(",") if p.strip()]
            if parts and all(p in known_attrs for p in parts):
                attribute = parts[0] if len(parts) == 1 else None
            else:
                return Classification(
                    intent="out_of_scope",
                    scheme_id=None,
                    attribute=None,
                    reason=f"attribute outside enum: {attribute}",
                    source="llm",
                )
        elif attribute and attribute not in known_attrs:
            # Closed enum: inventing an attribute is treated as out of scope.
            return Classification(
                intent="out_of_scope",
                scheme_id=None,
                attribute=None,
                reason=f"attribute outside enum: {attribute}",
                source="llm",
            )

    typed_intent: Intent = intent  # validated against prompts.INTENTS above

    if typed_intent != "factual":
        # Non-factual branches do not drive retrieval filters.
        scheme_id = scheme_id if typed_intent == "performance" else None
        attribute = None

    reason = data.get("reason") or "classified by LLM"
    if not isinstance(reason, str):
        reason = "classified by LLM"

    return Classification(
        intent=typed_intent,
        scheme_id=scheme_id,
        attribute=attribute,
        reason=reason.strip() or "classified by LLM",
        source="llm",
    )


def _default_complete(system: str, user: str) -> str:
    return chat_json(
        system=system,
        user=user,
        max_tokens=config.LLM_MAX_TOKENS_CLASSIFY,
    )


def classify(
    query: str,
    *,
    complete: CompleteFn | None = None,
    skip_rules: bool = False,
) -> Classification:
    """Classify a user query. Rules first; then one structured LLM call (+1 retry)."""
    normalized = _normalize(query)
    if not skip_rules:
        ruled = rule_advisory_precheck(normalized)
        if ruled is not None:
            return ruled

    scheme_ids = config.scheme_ids()
    system = prompts.classifier_system_prompt(scheme_ids)
    user = prompts.classifier_user_prompt(normalized)
    runner = complete or _default_complete

    last_error = "invalid classifier JSON"
    for _attempt in range(2):
        try:
            raw = runner(system, user)
            payload = _extract_json_object(raw)
            return validate_classification_payload(payload)
        except (LLMError, ValueError, json.JSONDecodeError, TypeError, KeyError) as exc:
            last_error = str(exc)
            continue

    return Classification(
        intent="out_of_scope",
        scheme_id=None,
        attribute=None,
        reason=f"invalid model JSON after retry: {last_error}",
        source="fallback",
    )
