"""Deterministic answer envelope: citation, date, sentence cap, grounding.

The LLM may draft candidate sentences. This module decides whether they may
be shown. On validation failure, regenerate once with a stricter prompt; a
second failure returns the safe refusal (no third LLM call).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable

from src import config
from src.guardrails.advice import insufficient_context, safe_refusal
from src.rag.generator import DraftResult, generate_draft

CompleteFn = Callable[[str, str], str]

_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_FOOTER_RE = re.compile(
    r"\s*Last updated from sources:\s*\S+.*$",
    re.IGNORECASE | re.DOTALL,
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9₹(\[\"'“])")
_DECIMAL_DOT_RE = re.compile(r"(?<=\d)\.(?=\d)")
_ABBREV_DOT_RE = re.compile(
    r"\b(Mr|Mrs|Ms|Dr|Rs|Ltd|Pvt|Inc|No|Min|Max|St|B\.Sc|B\.Com|B\.E|N\.V)\.",
    re.IGNORECASE,
)
_NUMBER_RE = re.compile(
    r"(?<![A-Za-z])(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?%?"
)

_ADVICE_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\byou should\b",
        r"\bwe recommend\b",
        r"\brecommend(?:ed|s|ation)?\b",
        r"\bbetter fund\b",
        r"\bbetter choice\b",
        r"\bsuitable\b",
        r"\bgood choice\b",
        r"\bconsider investing\b",
        r"\boutperform(?:s|ed|ing)?\b",
        r"\bmust buy\b",
        r"\bideal for\b",
        r"\bshould invest\b",
    )
)

# Policy-ish phrases that, if claimed in the answer, must appear in context.
_POLICY_PHRASES: tuple[str, ...] = (
    "exit load",
    "expense ratio",
    "lock-in",
    "lock in",
    "stamp duty",
    "riskometer",
    "minimum sip",
    "min sip",
    "direct growth",
)


@dataclass(frozen=True)
class FormatResult:
    ok: bool
    payload: dict[str, Any] | None = None
    reason: str = ""


def count_sentences(text: str) -> int:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return 0
    # Mask decimal points and common abbreviations so "0.98%" or "Mr." do not split sentences.
    masked = _DECIMAL_DOT_RE.sub("_", cleaned)
    masked = _ABBREV_DOT_RE.sub(lambda m: m.group(0).replace(".", "_"), masked)
    parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(masked) if p.strip()]
    return len(parts) if parts else 1


def strip_model_artifacts(text: str) -> str:
    """Remove URLs, any last-updated line the model invented, and stray NBSPs."""
    cleaned = (text or "").replace("\u202f", " ").replace("\u00a0", " ")
    cleaned = _URL_RE.sub("", cleaned)
    cleaned = _FOOTER_RE.sub("", cleaned)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    cleaned = re.sub(r" {2,}", " ", cleaned)
    return cleaned.strip(" \n\t-")


def find_advice_language(text: str) -> str | None:
    for pattern in _ADVICE_PATTERNS:
        match = pattern.search(text or "")
        if match:
            return match.group(0)
    return None


def _normalize_number(token: str) -> str:
    return token.replace(",", "").strip().lower()


def _numeric_key(token: str) -> tuple[float, bool] | None:
    norm = _normalize_number(token)
    if not norm:
        return None
    is_pct = norm.endswith("%")
    raw_num = norm[:-1] if is_pct else norm
    try:
        return (float(raw_num), is_pct)
    except ValueError:
        return None


def ungrounded_numbers(answer: str, context: str) -> list[str]:
    """Return numeric tokens in the answer that do not appear in context."""
    ctx = (context or "").lower()
    ctx_norm = ctx.replace(",", "")
    ctx_numeric_keys = {
        key
        for m in _NUMBER_RE.finditer(context or "")
        if (key := _numeric_key(m.group(0))) is not None
    }
    bad: list[str] = []
    for match in _NUMBER_RE.finditer(answer or ""):
        token = match.group(0)
        # Ignore lone years that are clearly footer leftovers (already stripped).
        norm = _normalize_number(token)
        if not norm:
            continue
        if norm in ctx_norm or token.lower() in ctx:
            continue
        key = _numeric_key(token)
        if key is not None and key in ctx_numeric_keys:
            continue
        bad.append(token)
    return bad


_POLICY_EQUIVALENTS: dict[str, tuple[str, ...]] = {
    "min sip": ("min sip", "minimum sip"),
    "minimum sip": ("minimum sip", "min sip"),
    "lock-in": ("lock-in", "lock in"),
    "lock in": ("lock in", "lock-in"),
}


def ungrounded_policy_phrases(answer: str, context: str) -> list[str]:
    """Policy phrases claimed in the answer must also appear in context."""
    ans = (answer or "").lower()
    ctx = (context or "").lower()
    bad: list[str] = []
    for phrase in _POLICY_PHRASES:
        if phrase in ans:
            accepted = _POLICY_EQUIVALENTS.get(phrase, (phrase,))
            if not any(variant in ctx for variant in accepted):
                bad.append(phrase)
    return bad


def primary_chunk(chunks: list[dict[str, Any]]) -> dict[str, Any] | None:
    return chunks[0] if chunks else None


def format_answer(
    draft: str,
    chunks: list[dict[str, Any]],
    *,
    context: str | None = None,
) -> FormatResult:
    """Validate draft and attach citation + last-updated from chunk metadata."""
    chunk = primary_chunk(chunks)
    if chunk is None:
        return FormatResult(ok=False, reason="no retrieved chunk for citation")

    source_url = (chunk.get("source_url") or "").strip()
    if not source_url:
        return FormatResult(ok=False, reason="chunk missing source_url")

    last_updated = chunk.get("last_updated")
    if last_updated is not None:
        last_updated = str(last_updated).strip() or None

    grounding_context = context if context is not None else "\n".join(
        (c.get("text") or "") for c in chunks
    )

    body = strip_model_artifacts(draft)
    if not body:
        return FormatResult(ok=False, reason="empty draft after stripping URLs/footer")

    sentences = count_sentences(body)
    if sentences > 3:
        return FormatResult(ok=False, reason=f"too many sentences ({sentences}>3)")

    advice = find_advice_language(body)
    if advice:
        return FormatResult(ok=False, reason=f"advice language: {advice}")

    bad_nums = ungrounded_numbers(body, grounding_context)
    if bad_nums:
        return FormatResult(
            ok=False,
            reason=f"ungrounded numbers: {', '.join(bad_nums[:5])}",
        )

    bad_phrases = ungrounded_policy_phrases(body, grounding_context)
    if bad_phrases:
        return FormatResult(
            ok=False,
            reason=f"ungrounded policy phrases: {', '.join(bad_phrases)}",
        )

    footer = (
        f"Last updated from sources: {last_updated}"
        if last_updated
        else None
    )
    text = f"{body} {footer}".strip() if footer else body

    return FormatResult(
        ok=True,
        payload={
            "type": "answer",
            "text": text,
            "citation_url": source_url,
            "last_updated": last_updated,
            "disclaimer": config.DISCLAIMER,
        },
        reason="ok",
    )


def produce_answer(
    question: str,
    chunks: list[dict[str, Any]],
    *,
    complete: CompleteFn | None = None,
) -> dict[str, Any]:
    """Draft → format; one stricter regenerate on failure; then safe refusal."""
    first = generate_draft(question, chunks, complete=complete)
    if first.status == "insufficient":
        return insufficient_context()
    if first.status != "draft" or not first.text:
        return safe_refusal(reason=first.reason or "generation failed")

    formatted = format_answer(first.text, list(first.chunks_used) or chunks, context=first.context)
    if formatted.ok and formatted.payload is not None:
        return formatted.payload

    # One regenerate with validator reason (no third call).
    second = generate_draft(
        question,
        chunks,
        complete=complete,
        strict_reason=formatted.reason or "failed validation",
    )
    if second.status == "insufficient":
        return insufficient_context()
    if second.status != "draft" or not second.text:
        return safe_refusal(reason=second.reason or formatted.reason)

    retry = format_answer(
        second.text,
        list(second.chunks_used) or chunks,
        context=second.context,
    )
    if retry.ok and retry.payload is not None:
        return retry.payload

    return safe_refusal(reason=retry.reason or formatted.reason)
