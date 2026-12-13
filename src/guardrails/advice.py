"""Fixed refusal / redirect copy. No LLM involvement."""

from __future__ import annotations

from typing import Any, Literal

from src import config

EducationSource = Literal["amfi", "sebi"]
ResponseType = Literal["answer", "refusal", "factsheet_redirect"]


def _payload(
    *,
    type: ResponseType,
    text: str,
    citation_url: str | None = None,
    last_updated: str | None = None,
) -> dict[str, Any]:
    return {
        "type": type,
        "text": text.strip(),
        "citation_url": citation_url,
        "last_updated": last_updated,
        "disclaimer": config.DISCLAIMER,
    }


def education_url(source: EducationSource = "amfi") -> str:
    if source == "sebi":
        return config.SEBI_EDUCATION_URL
    return config.AMFI_EDUCATION_URL


def pii_refusal() -> dict[str, Any]:
    """Hard block after the PII gate. Do not echo the user's identifiers."""
    return _payload(
        type="refusal",
        text=(
            "Please do not share personal or account identifiers "
            "(PAN, Aadhaar, account numbers, OTPs, email, or phone). "
            "I cannot process those details. Ask a facts-only question about "
            "an allowlisted HDFC scheme without sensitive information."
        ),
    )


def advisory_refusal(*, source: EducationSource = "amfi") -> dict[str, Any]:
    """Architecture §8.2 advisory template + one educational link."""
    link = education_url(source)
    return _payload(
        type="refusal",
        text=(
            "I can only share verified facts from official sources and cannot "
            "advise whether you should invest or which fund is better. "
            f"For investor education, see: {link}."
        ),
        citation_url=link,
    )


def out_of_scope_refusal() -> dict[str, Any]:
    return _payload(
        type="refusal",
        text=(
            "That is outside the facts I can cover. I only answer objective "
            "questions about the five allowlisted HDFC Direct Growth schemes "
            "(expense ratio, exit load, SIP minimum, riskometer, benchmark, "
            "category, and related scheme facts)."
        ),
    )


def insufficient_context() -> dict[str, Any]:
    """Architecture §8.2 insufficient-context template."""
    return _payload(
        type="refusal",
        text=(
            "I don’t have a verified source for that in the current corpus, "
            "so I can’t answer factually. Please ask about expense ratio, exit "
            "load, SIP minimum, riskometer, benchmark, or related scheme facts."
        ),
    )


def _scheme_from_manifest(scheme_id: str | None) -> dict[str, Any] | None:
    if not scheme_id:
        return None
    for scheme in config.load_manifest().get("schemes", []):
        if scheme.get("scheme_id") == scheme_id:
            return scheme
    return None


def performance_redirect(
    *,
    scheme_id: str | None = None,
    last_updated: str | None = None,
) -> dict[str, Any]:
    """Point only at ``factsheet_url`` from the manifest. Never invent a link.

    If the scheme is unknown or the factsheet is missing, refuse instead of
    guessing (Groww snapshots currently store null factsheet URLs).
    """
    scheme = _scheme_from_manifest(scheme_id)
    if scheme is None:
        return _payload(
            type="refusal",
            text=(
                "I can’t calculate or compare returns. Name one allowlisted "
                "HDFC scheme if you want the official factsheet link. "
                f"{config.DISCLAIMER}"
            ),
        )

    factsheet = scheme.get("factsheet_url")
    date = last_updated or scheme.get("last_updated")
    if not factsheet:
        return _payload(
            type="refusal",
            text=(
                "I can’t calculate or compare returns, and the official "
                "factsheet URL is not available in the current corpus for "
                f"{scheme.get('scheme_name', scheme_id)}. "
                "Please check the scheme page or AMC site for the factsheet. "
                f"{config.DISCLAIMER}"
            ),
            citation_url=scheme.get("source_url"),
            last_updated=date,
        )

    footer = f"Last updated from sources: {date}" if date else config.DISCLAIMER
    return _payload(
        type="factsheet_redirect",
        text=(
            f"I can’t calculate or compare returns. Please refer to the "
            f"official factsheet: {factsheet}. {footer}"
        ),
        citation_url=factsheet,
        last_updated=date,
    )


def safe_refusal(*, reason: str | None = None) -> dict[str, Any]:
    """Final envelope when generation/formatting fails twice."""
    detail = (
        " I couldn’t produce a grounded factual answer from the retrieved sources."
        if not reason
        else f" ({reason})"
    )
    return _payload(
        type="refusal",
        text=(
            "I can only share verified facts from the current corpus and "
            f"cannot complete that answer safely.{detail}"
        ),
    )
