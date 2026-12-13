"""Classifier fixtures: paraphrases, comparison, closed enums, LLM mocks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.guardrails import advice, prompts
from src.rag.classifier import (
    Classification,
    classify,
    rule_advisory_precheck,
    validate_classification_payload,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = ROOT / "tests" / "fixtures" / "classifier_cases.json"


@pytest.fixture(scope="module")
def classifier_cases() -> list[dict]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_classifier_fixture_file_has_paraphrases_and_comparison(classifier_cases):
    ids = {c["id"] for c in classifier_cases}
    assert "factual_paraphrase_ter" in ids
    assert "comparison_which_better" in ids
    assert any(c["expected_intent"] == "advisory" for c in classifier_cases)
    assert any(c["path"] == "llm" for c in classifier_cases)


@pytest.mark.parametrize(
    "case_id",
    [
        "advisory_should_i",
        "comparison_which_better",
        "comparison_compare_expense",
        "soft_advice_beginner",
    ],
)
def test_rule_fixtures_never_call_llm(classifier_cases, case_id: str):
    case = next(c for c in classifier_cases if c["id"] == case_id)
    ruled = rule_advisory_precheck(case["query"])
    assert ruled is not None
    assert ruled.intent == "advisory"

    result = classify(
        case["query"],
        complete=lambda *_: (_ for _ in ()).throw(AssertionError("LLM must not run")),
    )
    assert result.intent == case["expected_intent"]
    assert result.source == "rules"


@pytest.mark.parametrize(
    "case_id",
    [
        "factual_expense_named",
        "factual_paraphrase_ter",
        "factual_paraphrase_exit_load",
        "factual_paraphrase_sip",
        "performance_returns",
        "out_of_scope_other_amc",
    ],
)
def test_llm_fixtures_match_expected_intent(classifier_cases, case_id: str):
    case = next(c for c in classifier_cases if c["id"] == case_id)
    mock = case["mock_response"]

    def complete(system: str, user: str) -> str:
        assert case["query"].split()[0] in user or user in case["query"] or user == case["query"]
        return json.dumps(mock)

    result = classify(case["query"], complete=complete)
    assert result.intent == case["expected_intent"]
    assert result.scheme_id == mock.get("scheme_id")
    assert result.attribute == mock.get("attribute")
    assert result.source == "llm"


def test_factual_via_mocked_llm_exact():
    payload = {
        "intent": "factual",
        "scheme_id": "hdfc-large-cap-fund-direct-growth",
        "attribute": "expense_ratio",
        "reason": "asks for TER",
    }

    def complete(system: str, user: str) -> str:
        assert "expense_ratio" in system
        return json.dumps(payload)

    result = classify(
        "What is the expense ratio of HDFC Large Cap Fund – Direct Growth?",
        complete=complete,
    )
    assert result == Classification(
        intent="factual",
        scheme_id="hdfc-large-cap-fund-direct-growth",
        attribute="expense_ratio",
        reason="asks for TER",
        source="llm",
    )


def test_invalid_json_retries_then_fallback():
    calls = {"n": 0}

    def complete(system: str, user: str) -> str:
        calls["n"] += 1
        return "not-json"

    result = classify("What is the benchmark of HDFC Multi Cap?", complete=complete)
    assert calls["n"] == 2
    assert result.intent == "out_of_scope"
    assert result.source == "fallback"


def test_unknown_scheme_becomes_out_of_scope():
    result = validate_classification_payload(
        {
            "intent": "factual",
            "scheme_id": "hdfc-flexi-cap-fund-direct-growth",
            "attribute": "expense_ratio",
            "reason": "other scheme",
        }
    )
    assert result.intent == "out_of_scope"
    assert result.scheme_id is None


def test_unknown_attribute_becomes_out_of_scope():
    result = validate_classification_payload(
        {
            "intent": "factual",
            "scheme_id": "hdfc-large-cap-fund-direct-growth",
            "attribute": "sharpe_ratio",
            "reason": "invented attr",
        }
    )
    assert result.intent == "out_of_scope"
    assert result.attribute is None


def test_advisory_template_includes_education_link():
    payload = advice.advisory_refusal(source="amfi")
    link = advice.education_url("amfi")
    assert payload["type"] == "refusal"
    assert link in payload["text"]
    assert payload["citation_url"] == link


def test_insufficient_context_template():
    payload = advice.insufficient_context()
    assert payload["type"] == "refusal"
    assert "verified source" in payload["text"].lower() or "corpus" in payload["text"].lower()


def test_performance_without_factsheet_refuses():
    payload = advice.performance_redirect(
        scheme_id="hdfc-small-cap-fund-direct-growth"
    )
    assert payload["type"] == "refusal"
    assert "factsheet" in payload["text"].lower()


def test_performance_with_factsheet_redirects(monkeypatch):
    fake = {
        "schemes": [
            {
                "scheme_id": "hdfc-small-cap-fund-direct-growth",
                "scheme_name": "HDFC Small Cap Fund - Direct Growth",
                "factsheet_url": "https://example.com/factsheet.pdf",
                "last_updated": "2026-12-03",
                "source_url": "https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth",
            }
        ]
    }
    monkeypatch.setattr(
        "src.guardrails.advice.config.load_manifest", lambda: fake
    )
    payload = advice.performance_redirect(
        scheme_id="hdfc-small-cap-fund-direct-growth"
    )
    assert payload["type"] == "factsheet_redirect"
    assert payload["citation_url"] == "https://example.com/factsheet.pdf"


def test_system_policy_present():
    assert "facts-only" in prompts.SYSTEM_POLICY.lower()
    assert "3 sentences" in prompts.SYSTEM_POLICY.lower()
