"""Formatter fixtures: extra URL, missing footer, 4 sentences, ungrounded number, advice."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.guardrails.advice import insufficient_context
from src.rag.formatter import (
    count_sentences,
    find_advice_language,
    format_answer,
    produce_answer,
    strip_model_artifacts,
    ungrounded_numbers,
)
from src.rag.generator import build_context, generate_draft

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = ROOT / "tests" / "fixtures" / "formatter_cases.json"

CHUNK = {
    "chunk_id": "hdfc-large-cap-fund-direct-growth_expense_ratio",
    "scheme_id": "hdfc-large-cap-fund-direct-growth",
    "scheme_name": "HDFC Large Cap Fund - Direct Growth",
    "attribute": "expense_ratio",
    "value": "0.98%",
    "text": (
        "HDFC Large Cap Fund - Direct Growth: expense ratio (TER) is 0.98%."
    ),
    "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    "factsheet_url": None,
    "last_updated": "2026-12-03",
}


@pytest.fixture(scope="module")
def formatter_cases() -> list[dict]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_formatter_fixture_covers_required_cases(formatter_cases):
    ids = {c["id"] for c in formatter_cases}
    assert ids >= {
        "extra_url",
        "missing_footer",
        "four_sentences",
        "number_not_in_context",
        "good_choice_advice",
    }


@pytest.mark.parametrize(
    "case_id",
    [
        "extra_url",
        "missing_footer",
        "four_sentences",
        "number_not_in_context",
        "good_choice_advice",
    ],
)
def test_formatter_cases_from_fixture(formatter_cases, case_id: str):
    case = next(c for c in formatter_cases if c["id"] == case_id)
    result = format_answer(case["draft"], [CHUNK])
    assert result.ok is case["expect_ok"]
    if case["expect_ok"]:
        assert result.payload is not None
        if "assert_citation" in case:
            assert result.payload["citation_url"] == case["assert_citation"]
        if "require_footer" in case:
            assert case["require_footer"] in result.payload["text"]
        for forbidden in case.get("forbid_in_text", []):
            assert forbidden not in result.payload["text"]
    else:
        assert case["reason_contains"] in result.reason


def test_count_sentences():
    assert count_sentences("One. Two. Three.") == 3
    assert count_sentences("Only one sentence") == 1


def test_strip_model_url_and_footer():
    raw = (
        "Expense ratio is 0.98%. See https://evil.example/x "
        "Last updated from sources: 2099-01-01"
    )
    cleaned = strip_model_artifacts(raw)
    assert "http" not in cleaned.lower()
    assert "2099" not in cleaned
    assert "0.98%" in cleaned


def test_good_choice_phrase_detected():
    draft = "The expense ratio is 0.98%. This is a good choice."
    assert find_advice_language(draft)
    assert ungrounded_numbers("Expense ratio is 1.25%.", CHUNK["text"]) == ["1.25%"]


def test_build_context_caps_chars(monkeypatch):
    from src import config

    monkeypatch.setattr(config, "LLM_CONTEXT_CHARS", 40)
    long_chunk = dict(CHUNK, text="A" * 200)
    ctx = build_context([long_chunk])
    assert len(ctx) <= 40


def test_unavailable_skips_llm():
    bad = dict(CHUNK, value="unavailable", text="lock in unavailable")
    calls: list[tuple[str, str]] = []

    def boom(system: str, user: str) -> str:
        calls.append((system, user))
        raise AssertionError("must not call LLM")

    draft = generate_draft("What is lock-in?", [bad], complete=boom)
    assert draft.status == "insufficient"
    assert calls == []
    assert produce_answer("What is lock-in?", [bad], complete=boom)[
        "type"
    ] == insufficient_context()["type"]


def test_produce_answer_regenerates_once_then_accepts():
    calls: list[str] = []

    def complete(system: str, user: str) -> str:
        calls.append(user)
        if len(calls) == 1:
            return "Expense ratio is 9.99%. This is a good choice."
        return "HDFC Large Cap Fund - Direct Growth expense ratio (TER) is 0.98%."

    payload = produce_answer(
        "What is the expense ratio?",
        [CHUNK],
        complete=complete,
    )
    assert len(calls) == 2
    assert payload["type"] == "answer"
    assert "0.98%" in payload["text"]
    assert "good choice" not in payload["text"].lower()


def test_produce_answer_second_failure_safe_refusal():
    def complete(system: str, user: str) -> str:
        return "Expense ratio is 9.99%. You should buy this fund."

    payload = produce_answer(
        "What is the expense ratio?",
        [CHUNK],
        complete=complete,
    )
    assert payload["type"] == "refusal"
    assert "safely" in payload["text"].lower() or "verified" in payload["text"].lower()
