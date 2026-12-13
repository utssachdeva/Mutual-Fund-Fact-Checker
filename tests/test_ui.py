"""Unit tests for Phase 4 UI rendering helpers."""

from __future__ import annotations

from src import config
from src.guardrails.advice import (
    advisory_refusal,
    insufficient_context,
    performance_redirect,
    pii_refusal,
)
from src.ui.components import (
    EXAMPLE_QUESTIONS,
    classify_visual_kind,
    render_allowlist_footer,
    render_disclaimer_bar,
    render_header,
    render_idle_card,
    render_response_card,
)


def test_disclaimer_and_examples_present():
    assert len(EXAMPLE_QUESTIONS) == 3
    bar = render_disclaimer_bar()
    assert config.DISCLAIMER in bar
    header = render_header()
    assert "FundFacts" in header
    assert "HDFC" in header


def test_factual_answer_renders_citation_and_last_updated():
    response = {
        "type": "answer",
        "text": "HDFC Large Cap Fund - Direct Growth has an expense ratio of 0.98%.",
        "citation_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
        "last_updated": "2026-12-03",
        "disclaimer": config.DISCLAIMER,
    }
    assert classify_visual_kind(response) == "answer"
    rendered = render_response_card(response)
    assert "ff-card-fact" in rendered
    assert "0.98%" in rendered
    assert "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth" in rendered
    assert "Last updated from sources: 2026-12-03" in rendered


def test_advisory_refusal_distinct_from_fact_card():
    response = advisory_refusal()
    assert classify_visual_kind(response) == "refusal"
    rendered = render_response_card(response)
    assert "ff-card-refusal" in rendered
    assert "ff-card-fact" not in rendered
    assert config.AMFI_EDUCATION_URL in rendered


def test_insufficient_context_uses_calm_notice():
    response = insufficient_context()
    assert classify_visual_kind(response) == "insufficient"
    rendered = render_response_card(response)
    assert "ff-card-insufficient" in rendered
    assert "Insufficient verified context" in rendered


def test_factsheet_redirect_distinct_treatment():
    response = {
        "type": "factsheet_redirect",
        "text": "I can't calculate returns. Please refer to the official factsheet.",
        "citation_url": "https://www.hdfcfund.com/factsheet.pdf",
        "last_updated": "2026-12-03",
        "disclaimer": config.DISCLAIMER,
    }
    assert classify_visual_kind(response) == "factsheet_redirect"
    rendered = render_response_card(response)
    assert "ff-card-redirect" in rendered
    assert "https://www.hdfcfund.com/factsheet.pdf" in rendered


def test_pii_refusal_and_html_escaping():
    response = pii_refusal()
    assert classify_visual_kind(response) == "refusal"
    xss = {
        "type": "answer",
        "text": "<script>alert(1)</script> 0.98%",
        "citation_url": "javascript:alert(1)",
        "last_updated": "2026-12-03",
        "disclaimer": config.DISCLAIMER,
    }
    rendered = render_response_card(xss)
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered
    assert "javascript:" not in rendered


def test_allowlist_footer_lists_all_five_schemes():
    footer = render_allowlist_footer(
        active_url="https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
    )
    assert footer.count("ff-allowlist-item") == 5
    assert "is-active" in footer
    assert render_idle_card()
    assert performance_redirect(scheme_id=None)["type"] == "refusal"
