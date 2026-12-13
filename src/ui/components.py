"""Pure HTML/CSS rendering helpers for the FundFacts Streamlit UI.

Implements the FundFacts Design System tokens and states from
`stitch_fundfacts_minimal_faq_assistant/`:
- Persistent sticky disclaimer bar
- Brand & welcome header
- Distinct answer cards: factual answer, advisory/policy refusal,
  factsheet redirect, insufficient context, and idle readiness
- Quiet supported schemes allowlist footer

All dynamic text and URLs are HTML-escaped before interpolation.
"""

from __future__ import annotations

import html
import re
from typing import Any, Literal
from urllib.parse import urlparse

from src import config

_TRAILING_FOOTER_RE = re.compile(
    r"\s*Last updated from sources:\s*\S+.*$",
    re.IGNORECASE | re.DOTALL,
)

EXAMPLE_QUESTIONS: tuple[str, str, str] = (
    "What is the expense ratio of HDFC Large Cap Fund – Direct Growth?",
    "What is the exit load for HDFC Mid Cap Fund – Direct Growth?",
    "What is the minimum SIP amount for HDFC Small Cap Fund – Direct Growth?",
)

VisualKind = Literal["answer", "factsheet_redirect", "insufficient", "refusal"]

# Inline SVG icons — never rely on icon fonts (Material Symbols can render as raw ligature text).
_ICONS: dict[str, str] = {
    "info": (
        '<svg class="ff-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/></svg>'
    ),
    "sprout": (
        '<svg class="ff-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true"><path d="M7 20h10"/><path d="M10 20c5.5-2.5.8-6.4 3-10"/>'
        '<path d="M9.5 9.4c1.1.8 1.8 2.2 2.3 3.7-2 .4-3.5.4-4.8-.3-1.2-.6-2.3-1.9-3-4.2 '
        '2.8-.5 4.4 0 5.5.8z"/><path d="M14.1 6a7 7 0 0 0-1.1 4c1.9-.1 3.3-.6 '
        '4.3-1.4 1-1 1.6-2.3 1.7-4.6-2.7.1-4 1-4.9 2z"/></svg>'
    ),
    "external": (
        '<svg class="ff-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true"><path d="M15 3h6v6"/><path d="M10 14 21 3"/>'
        '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></svg>'
    ),
    "badge-check": (
        '<svg class="ff-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true"><path d="M3.85 8.62a4 4 0 0 1 4.78-4.77 4 4 0 0 1 6.74 0 4 4 0 0 1 '
        '4.78 4.78 4 4 0 0 1 0 6.74 4 4 0 0 1-4.77 4.78 4 4 0 0 1-6.75 0 4 4 0 0 1-4.78-4.77 '
        '4 4 0 0 1 0-6.76Z"/><path d="m9 12 2 2 4-4"/></svg>'
    ),
    "file": (
        '<svg class="ff-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true"><path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 '
        '2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/></svg>'
    ),
    "search-x": (
        '<svg class="ff-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true"><path d="m13.5 8.5-5 5"/><path d="m8.5 8.5 5 5"/>'
        '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>'
    ),
    "compass": (
        '<svg class="ff-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true"><circle cx="12" cy="12" r="10"/>'
        '<polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/></svg>'
    ),
}


def _icon(name: str) -> str:
    return _ICONS.get(name, _ICONS["info"])


CSS = """
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Manrope:wght@600;700;800&display=swap" rel="stylesheet">
<style>
  :root {
    --paper-bg: #F6F8F6;
    --surface-low: #EEF3F0;
    --surface-white: #FFFFFF;
    --disclaimer-surface: #E3F1EB;
    --on-disclaimer-surface: #0A5541;
    --fact-surface: #E3F1EB;
    --on-fact-surface: #0A5541;
    --fact-border: #D7E0DB;
    --refusal-surface: #E7EFF7;
    --on-refusal-surface: #2D5F8B;
    --refusal-border: #D7E0DB;
    --redirect-surface: #FDF1DE;
    --on-redirect-surface: #7A4A06;
    --redirect-border: #D7E0DB;
    --primary: #0D6B52;
    --primary-container: #0A5541;
    --on-primary: #FFFFFF;
    --on-surface: #13261F;
    --on-surface-variant: #4C5E56;
    --outline-variant: #D7E0DB;
  }

  /* Page background & typography */
  html, body, [data-testid="stAppViewContainer"], .stApp {
    background: var(--paper-bg) !important;
    color: var(--on-surface) !important;
    font-family: "Inter", system-ui, sans-serif !important;
  }

  /* Hide default Streamlit chrome for a calm, minimal surface */
  #MainMenu, footer, [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"] {
    display: none !important;
  }

  .block-container {
    max-width: 720px !important;
    padding-top: 0 !important;
    padding-left: 24px !important;
    padding-right: 24px !important;
    padding-bottom: 48px !important;
  }

  .ff-icon {
    display: inline-block;
    vertical-align: middle;
    flex-shrink: 0;
  }

  /* Sticky persistent disclaimer bar (full-bleed) */
  .ff-disclaimer-bar {
    position: sticky;
    top: 0;
    z-index: 999;
    width: 100vw;
    margin-left: calc(50% - 50vw);
    background-color: var(--disclaimer-surface);
    color: var(--on-disclaimer-surface);
    border-bottom: 1px solid var(--outline-variant);
    padding: 8px 24px;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    margin-bottom: 32px;
  }
  .ff-disclaimer-bar .ff-icon {
    color: var(--primary);
  }
  .ff-disclaimer-strong {
    font-size: 13px;
    font-weight: 700;
    line-height: 18px;
    letter-spacing: 0.15px;
    color: var(--on-disclaimer-surface);
  }
  .ff-disclaimer-sub {
    font-size: 13px;
    font-weight: 400;
    line-height: 20px;
    color: var(--on-surface-variant);
  }

  /* Brand & Welcome Header */
  .ff-header {
    display: flex;
    flex-direction: column;
    gap: 8px;
    margin-bottom: 24px;
  }
  .ff-header-top {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
  }
  .ff-brand {
    font-family: "Manrope", system-ui, sans-serif !important;
    font-size: 40px !important;
    font-weight: 600 !important;
    line-height: 48px !important;
    letter-spacing: -0.5px !important;
    color: var(--primary) !important;
    margin: 0 !important;
  }
  .ff-subtitle {
    font-size: 13px;
    font-weight: 700;
    color: var(--on-surface-variant);
    letter-spacing: 0.15px;
  }
  .ff-welcome {
    font-size: 17px;
    line-height: 26px;
    color: var(--on-surface);
    margin: 0;
    max-width: 65ch;
  }

  /* Query composer form container */
  [data-testid="stForm"] {
    background-color: var(--surface-white) !important;
    border: 1px solid var(--outline-variant) !important;
    border-radius: 12px !important;
    padding: 16px !important;
  }
  [data-testid="stForm"] label p {
    font-size: 13px !important;
    font-weight: 700 !important;
    color: var(--on-surface) !important;
  }
  [data-testid="stTextInput"] input {
    background-color: var(--surface-white) !important;
    color: var(--on-surface) !important;
    border: 1px solid var(--outline-variant) !important;
    border-radius: 8px !important;
    font-family: "PT Sans", sans-serif !important;
    font-size: 15px !important;
    padding: 8px 14px !important;
  }
  [data-testid="stTextInput"] input:focus {
    border-color: var(--primary) !important;
    box-shadow: 0 0 0 2px rgba(0, 52, 47, 0.2) !important;
  }
  /* Hide Streamlit's overlaid "Press Enter to submit form" hint so it never
     overlaps typed text or the placeholder inside the input box. */
  [data-testid="InputInstructions"] {
    display: none !important;
  }
  [data-testid="stFormSubmitButton"] button {
    background-color: var(--primary) !important;
    color: var(--on-primary) !important;
    border: 1px solid var(--primary) !important;
    border-radius: 8px !important;
    font-family: "PT Sans", sans-serif !important;
    font-size: 14px !important;
    font-weight: 700 !important;
    padding: 8px 20px !important;
    min-height: 40px !important;
    transition: background-color 120ms ease-out !important;
  }
  [data-testid="stFormSubmitButton"] button:hover {
    background-color: var(--primary-container) !important;
    border-color: var(--primary-container) !important;
  }
  .ff-privacy-hint {
    font-size: 13px;
    line-height: 20px;
    color: var(--on-surface-variant);
    margin: 6px 0 0 0;
  }

  /* Example question chips (Streamlit secondary buttons) */
  .ff-section-label {
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.2px;
    color: var(--on-surface-variant);
    margin: 16px 0 8px 0;
    display: block;
  }
  div.stButton > button {
    background-color: var(--surface-white) !important;
    color: var(--on-surface) !important;
    border: 1px solid var(--outline-variant) !important;
    border-radius: 8px !important;
    font-family: "PT Sans", sans-serif !important;
    font-size: 13px !important;
    font-weight: 400 !important;
    line-height: 20px !important;
    text-align: left !important;
    justify-content: flex-start !important;
    padding: 8px 14px !important;
    width: 100% !important;
    transition: border-color 120ms ease-out, background-color 120ms ease-out !important;
  }
  div.stButton > button:hover {
    border-color: var(--primary) !important;
    background-color: var(--fact-surface) !important;
    color: var(--on-fact-surface) !important;
  }

  /* Answer / status cards */
  .ff-card {
    border-radius: 12px;
    padding: 24px;
    margin-top: 24px;
    display: flex;
    flex-direction: column;
    gap: 16px;
  }
  .ff-card-idle {
    background-color: var(--surface-low);
    border: 1px solid var(--outline-variant);
    padding: 16px 20px;
    flex-direction: row;
    align-items: center;
    gap: 10px;
  }
  .ff-card-fact {
    background-color: var(--surface-white);
    border: 1px solid var(--fact-border);
  }
  .ff-card-refusal {
    background-color: var(--refusal-surface);
    border: 1px solid var(--refusal-border);
    color: var(--on-refusal-surface);
  }
  .ff-card-redirect {
    background-color: var(--redirect-surface);
    border: 1px solid var(--redirect-border);
    color: var(--on-redirect-surface);
  }
  .ff-card-insufficient {
    background-color: var(--surface-low);
    border: 1px solid var(--outline-variant);
  }
  .ff-card-header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .ff-card-title-row {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .ff-card-title {
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.15px;
    margin: 0;
  }
  .ff-card-badge {
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.2px;
  }
  .ff-fact-body {
    font-size: 17px;
    line-height: 26px;
    color: var(--on-surface);
    font-variant-numeric: tabular-nums;
    margin: 0;
  }
  .ff-body-md {
    font-size: 15px;
    line-height: 23px;
    margin: 0;
  }
  .ff-card-footer {
    padding-top: 14px;
    border-top: 1px solid var(--outline-variant);
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }
  .ff-card-refusal .ff-card-footer {
    border-top-color: var(--refusal-border);
  }
  .ff-card-redirect .ff-card-footer {
    border-top-color: var(--redirect-border);
  }
  .ff-link {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 13px;
    font-weight: 700;
    text-decoration: underline;
    text-underline-offset: 4px;
    color: var(--primary) !important;
  }
  .ff-card-refusal .ff-link {
    color: var(--on-refusal-surface) !important;
  }
  .ff-redirect-btn {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 8px 16px;
    border-radius: 8px;
    border: 1px solid var(--redirect-border);
    background-color: var(--surface-white);
    color: var(--on-redirect-surface) !important;
    font-size: 14px;
    font-weight: 700;
    text-decoration: none !important;
  }
  .ff-redirect-btn:hover {
    background-color: var(--surface-low);
  }
  .ff-mono {
    font-family: "Red Hat Mono", monospace;
    font-size: 12px;
    font-weight: 500;
    line-height: 18px;
    font-variant-numeric: tabular-nums;
    color: var(--on-surface-variant);
  }

  /* Quiet supported schemes allowlist footer */
  .ff-allowlist {
    margin-top: 32px;
    padding-top: 16px;
    border-top: 1px solid var(--outline-variant);
  }
  .ff-allowlist-list {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    list-style: none;
    padding: 0;
    margin: 8px 0 0 0;
  }
  .ff-allowlist-item {
    padding: 4px 10px;
    border-radius: 6px;
    background-color: var(--surface-low);
    border: 1px solid var(--outline-variant);
    font-size: 13px;
    color: var(--on-surface-variant);
  }
  .ff-allowlist-item.is-active {
    background-color: var(--fact-surface);
    border-color: var(--fact-border);
    color: var(--on-fact-surface);
  }

  /* Data freshness & on-demand refresh status */
  .ff-refresh-meta {
    font-size: 13px;
    line-height: 20px;
    color: var(--on-surface-variant);
    margin: 0;
  }
  .ff-refresh-status {
    border-radius: 8px;
    padding: 10px 14px;
    margin: 8px 0 16px 0;
    font-size: 13px;
    line-height: 20px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .ff-refresh-ok {
    background-color: var(--fact-surface);
    border: 1px solid var(--fact-border);
    color: var(--on-fact-surface);
  }
  .ff-refresh-err {
    background-color: var(--refusal-surface);
    border: 1px solid var(--refusal-border);
    color: var(--on-refusal-surface);
  }

  @media (max-width: 640px) {
    .block-container {
      padding-left: 16px !important;
      padding-right: 16px !important;
    }
    .ff-brand {
      font-size: 30px !important;
      line-height: 36px !important;
    }
    .ff-disclaimer-bar {
      padding: 8px 14px;
      flex-wrap: wrap;
    }
  }
</style>
"""


def _safe_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return None
    return url


def _link_label(url: str) -> str:
    host = (urlparse(url).netloc or "").lower()
    if "amfiindia.com" in host:
        return "AMFI Investor Education"
    if "sebi.gov.in" in host:
        return "SEBI Investor Education Portal"
    if "groww.in" in host:
        return "Provided scheme page (Groww corpus)"
    if "hdfcfund.com" in host or "hdfcmutual" in host:
        return "HDFC Mutual Fund · official page"
    return "Official source"


def classify_visual_kind(response: dict[str, Any]) -> VisualKind:
    """Map pipeline response dict to one of the four Stitch card treatments."""
    rtype = response.get("type")
    if rtype == "answer":
        return "answer"
    if rtype == "factsheet_redirect":
        return "factsheet_redirect"
    text = (response.get("text") or "").lower()
    if "verified source for that in the current corpus" in text or "enough verified context" in text:
        return "insufficient"
    return "refusal"


def render_disclaimer_bar() -> str:
    disclaimer = html.escape(config.DISCLAIMER)
    return (
        '<div role="region" aria-label="Persistent disclaimer" class="ff-disclaimer-bar">'
        f"{_icon('info')}"
        f'<span class="ff-disclaimer-strong">{disclaimer}</span>'
        '<span class="ff-disclaimer-sub">Answers come only from official and provided scheme sources.</span>'
        "</div>"
    )


def render_header() -> str:
    return (
        '<header class="ff-header">'
        '<div class="ff-header-top">'
        '<h1 class="ff-brand">FundFacts</h1>'
        '<span class="ff-subtitle">HDFC Scheme Facts Assistant</span>'
        "</div>"
        '<p class="ff-welcome">'
        "A facts-only reference assistant for five HDFC Direct Growth mutual fund schemes. "
        "Answers come from official HDFC MF / AMFI / SEBI sources and the provided scheme "
        "corpus. Ask about expense ratios, exit loads, minimum SIP amounts, riskometer "
        "levels, benchmarks, or statement steps."
        "</p>"
        "</header>"
    )


def render_idle_card() -> str:
    return (
        '<div class="ff-card ff-card-idle" role="status">'
        f'<span style="color: var(--primary);">{_icon("sprout")}</span>'
        '<p class="ff-body-md" style="color: var(--on-surface-variant);">'
        "Every good decision starts with the right facts. Pick an example or ask your own question."
        "</p>"
        "</div>"
    )


def render_response_card(response: dict[str, Any]) -> str:
    kind = classify_visual_kind(response)
    text = html.escape(response.get("text") or "")
    url = _safe_url(response.get("citation_url"))
    last_updated = response.get("last_updated")
    disclaimer = html.escape(response.get("disclaimer") or config.DISCLAIMER)

    if kind == "answer":
        raw_text = response.get("text") or ""
        if last_updated:
            # Formatter appends `Last updated from sources: ...` to text; avoid
            # rendering it twice since the card footer displays it in monospace.
            raw_text = _TRAILING_FOOTER_RE.sub("", raw_text).strip()
        body_text = html.escape(raw_text)
        link_html = ""
        if url:
            label = html.escape(_link_label(url))
            safe_href = html.escape(url, quote=True)
            link_html = (
                f'<a class="ff-link" href="{safe_href}" target="_blank" rel="noopener noreferrer">'
                f"<span>{label}</span>"
                f"{_icon('external')}"
                "</a>"
            )
        date_html = (
            f'<span class="ff-mono">Last updated from sources: {html.escape(str(last_updated))}</span>'
            if last_updated
            else ""
        )
        return (
            '<article class="ff-card ff-card-fact" aria-label="Verified scheme fact">'
            '<div class="ff-card-header">'
            '<div class="ff-card-title-row" style="color: var(--on-fact-surface);">'
            f"{_icon('badge-check')}"
            '<span class="ff-card-title">Verified fact</span>'
            "</div>"
            f'<span class="ff-card-badge" style="color: var(--on-surface-variant);">{disclaimer}</span>'
            "</div>"
            f'<p class="ff-fact-body">{body_text}</p>'
            '<div class="ff-card-footer">'
            f"{link_html}{date_html}"
            "</div>"
            "</article>"
        )

    if kind == "factsheet_redirect":
        link_html = ""
        if url:
            safe_href = html.escape(url, quote=True)
            link_html = (
                f'<a class="ff-redirect-btn" href="{safe_href}" target="_blank" rel="noopener noreferrer">'
                f"{_icon('external')}"
                "<span>Open Official HDFC Factsheet</span>"
                "</a>"
            )
        return (
            '<article class="ff-card ff-card-redirect" aria-label="Official factsheet required">'
            '<div class="ff-card-header">'
            '<div class="ff-card-title-row">'
            f"{_icon('file')}"
            '<span class="ff-card-title">Performance lives in the factsheet</span>'
            "</div>"
            '<span class="ff-card-badge">No computed returns</span>'
            "</div>"
            f'<p class="ff-body-md">{text}</p>'
            '<div class="ff-card-footer">'
            f"{link_html}"
            f'<span class="ff-body-md" style="font-size: 13px;">{disclaimer}</span>'
            "</div>"
            "</article>"
        )

    if kind == "insufficient":
        return (
            '<div class="ff-card ff-card-insufficient" role="region" aria-label="Insufficient context notice">'
            '<div class="ff-card-title-row" style="color: var(--on-surface);">'
            f'<span style="color: var(--on-surface-variant);">{_icon("search-x")}</span>'
            '<span class="ff-card-title" style="font-size: 16px;">Couldn\'t verify that</span>'
            "</div>"
            f'<p class="ff-body-md" style="color: var(--on-surface-variant);">{text}</p>'
            "</div>"
        )

    # Refusal (advisory / comparison / PII / out-of-scope / missing factsheet)
    footer_html = ""
    if url:
        label = html.escape(_link_label(url))
        safe_href = html.escape(url, quote=True)
        footer_html = (
            '<div class="ff-card-footer">'
            f'<a class="ff-link" href="{safe_href}" target="_blank" rel="noopener noreferrer">'
            f"<span>{label}</span>"
            f"{_icon('external')}"
            "</a>"
            '<span class="ff-body-md" style="font-size: 13px;">'
            "Consult a SEBI-registered adviser for personalized guidance."
            "</span>"
            "</div>"
        )
    return (
        '<article class="ff-card ff-card-refusal" aria-label="Outside facts-only scope">'
        '<div class="ff-card-header">'
        '<div class="ff-card-title-row">'
        f"{_icon('compass')}"
        '<span class="ff-card-title">I can only share facts</span>'
        "</div>"
        '<span class="ff-card-badge">No investment advice</span>'
        "</div>"
        f'<p class="ff-body-md">{text}</p>'
        f"{footer_html}"
        "</article>"
    )


def render_refresh_meta(last_updated: str | None) -> str:
    date_part = (
        f"Data last updated: <span class=\"ff-mono\">{html.escape(str(last_updated))}</span>"
        if last_updated
        else "Data last updated: <span class=\"ff-mono\">unknown</span>"
    )
    return (
        '<p class="ff-refresh-meta">'
        f"{date_part} · Auto-refreshes daily at 10:30 AM IST"
        "</p>"
    )


def render_refresh_status(
    *,
    ok: bool,
    message: str,
    actions_url: str | None = None,
) -> str:
    cls = "ff-refresh-status ff-refresh-ok" if ok else "ff-refresh-status ff-refresh-err"
    safe_msg = html.escape(message)
    safe_url = _safe_url(actions_url)
    link_html = ""
    if safe_url:
        href = html.escape(safe_url, quote=True)
        link_html = (
            f'<a class="ff-link" href="{href}" target="_blank" rel="noopener noreferrer">'
            "<span>View GitHub Actions</span>"
            f"{_icon('external')}"
            "</a>"
        )
    return f'<div class="{cls}" role="status"><span>{safe_msg}</span>{link_html}</div>'


def render_allowlist_footer(active_url: str | None = None) -> str:
    schemes = config.scheme_allowlist()
    items = []
    for scheme in schemes:
        name = html.escape(scheme["scheme_name"])
        cls = "ff-allowlist-item is-active" if active_url and scheme["source_url"] == active_url else "ff-allowlist-item"
        items.append(f'<li class="{cls}">{name}</li>')
    return (
        '<footer class="ff-allowlist" aria-label="Supported schemes">'
        '<span class="ff-section-label" style="margin-top: 0;">Supported schemes (Direct – Growth)</span>'
        f'<ul class="ff-allowlist-list">{"".join(items)}</ul>'
        "</footer>"
    )
