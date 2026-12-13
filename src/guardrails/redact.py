"""Strip PII-shaped tokens before anything is logged or stored."""

import re

_PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.IGNORECASE)
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_AADHAAR = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
_PHONE = re.compile(r"(?:(?:\+91|91)[\s-]?)?[6-9]\d{9}\b")
_OTP = re.compile(
    r"\b(?:otp|one[\s-]?time(?:\s+password)?)(?:[\s:.-]+(?:is|code|no\.?|number|#))?[\s:.-]*\d{4,8}\b",
    re.IGNORECASE,
)
_LONG_DIGITS = re.compile(r"\b\d{9,18}\b")

_REPLACEMENTS = (
    (_EMAIL, "[REDACTED_EMAIL]"),
    (_PAN, "[REDACTED_PAN]"),
    (_OTP, "[REDACTED_OTP]"),
    (_PHONE, "[REDACTED_PHONE]"),
    (_AADHAAR, "[REDACTED_AADHAAR]"),
    (_LONG_DIGITS, "[REDACTED_ACCOUNT]"),
)


def redact(text: str) -> str:
    """Replace PAN, Aadhaar, account, OTP, email, and phone tokens."""
    if not text:
        return text
    cleaned = text
    for pattern, token in _REPLACEMENTS:
        cleaned = pattern.sub(token, cleaned)
    return cleaned
