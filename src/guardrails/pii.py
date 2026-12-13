"""PII gate: block sensitive identifiers before any LLM call.

Detection is regex-only. Never log the raw matched span; callers should log
only that a block occurred (and may pass text through ``redact`` if needed).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Same shapes as redact.py — keep detection and redaction aligned.
_PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.IGNORECASE)
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_AADHAAR = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
_PHONE = re.compile(r"(?:(?:\+91|91)[\s-]?)?[6-9]\d{9}\b")
_OTP = re.compile(
    r"\b(?:otp|one[\s-]?time(?:\s+password)?)(?:[\s:.-]+(?:is|code|no\.?|number|#))?[\s:.-]*\d{4,8}\b",
    re.IGNORECASE,
)
_ACCOUNT = re.compile(r"\b\d{9,18}\b")

_CHECKS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("pan", _PAN),
    ("email", _EMAIL),
    ("otp", _OTP),
    ("phone", _PHONE),
    ("aadhaar", _AADHAAR),
    ("account", _ACCOUNT),
)


@dataclass(frozen=True)
class PIIScanResult:
    """Outcome of scanning a query for blocked identifier shapes."""

    blocked: bool
    kinds: tuple[str, ...]

    @property
    def reason(self) -> str:
        if not self.blocked:
            return "clean"
        return "pii:" + ",".join(self.kinds)


def scan_pii(text: str) -> PIIScanResult:
    """Return which PII kinds appear. Does not echo or log the matches."""
    if not text:
        return PIIScanResult(blocked=False, kinds=())
    found: list[str] = []
    for kind, pattern in _CHECKS:
        if pattern.search(text):
            found.append(kind)
    return PIIScanResult(blocked=bool(found), kinds=tuple(found))


def contains_pii(text: str) -> bool:
    """True when the query must be refused and must not reach an LLM."""
    return scan_pii(text).blocked
