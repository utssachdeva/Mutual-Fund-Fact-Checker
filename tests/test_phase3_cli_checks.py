"""Phase 3 CLI checks table — expected type + whether the generator runs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import config
from src.rag.classifier import Classification
from src.rag.pipeline import ask

ROOT = Path(__file__).resolve().parents[1]
CLI_PATH = ROOT / "tests" / "fixtures" / "cli_checks.json"

CHUNK = {
    "chunk_id": "hdfc-large-cap-fund-direct-growth_expense_ratio",
    "scheme_id": "hdfc-large-cap-fund-direct-growth",
    "attribute": "expense_ratio",
    "value": "0.98%",
    "text": "HDFC Large Cap Fund - Direct Growth: expense ratio (TER) is 0.98%.",
    "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
    "last_updated": "2026-12-03",
}


@pytest.fixture(scope="module")
def cli_cases() -> list[dict]:
    return json.loads(CLI_PATH.read_text(encoding="utf-8"))


def _classify_for(case: dict) -> Classification:
    mapping = {
        "factual_expense": Classification(
            intent="factual",
            scheme_id="hdfc-large-cap-fund-direct-growth",
            attribute="expense_ratio",
            reason="cli",
            source="llm",
        ),
        "advisory_should_i": Classification(
            intent="advisory",
            scheme_id=None,
            attribute=None,
            reason="cli",
            source="rules",
        ),
        "comparison_better": Classification(
            intent="advisory",
            scheme_id=None,
            attribute=None,
            reason="cli",
            source="rules",
        ),
        "performance_returns": Classification(
            intent="performance",
            scheme_id="hdfc-small-cap-fund-direct-growth",
            attribute=None,
            reason="cli",
            source="llm",
        ),
    }
    # PII never reaches classify.
    return mapping[case["id"]]


@pytest.mark.parametrize(
    "case_id",
    [
        "factual_expense",
        "advisory_should_i",
        "comparison_better",
        "performance_returns",
        "pii_pan",
    ],
)
def test_cli_check_row(cli_cases, case_id: str, monkeypatch):
    case = next(c for c in cli_cases if c["id"] == case_id)
    produce_calls: list[tuple] = []

    def produce_fn(q: str, hits: list) -> dict:
        produce_calls.append((q, hits))
        return {
            "type": "answer",
            "text": (
                "HDFC Large Cap Fund - Direct Growth expense ratio (TER) is 0.98%. "
                "Last updated from sources: 2026-12-03"
            ),
            "citation_url": CHUNK["source_url"],
            "last_updated": "2026-12-03",
            "disclaimer": config.DISCLAIMER,
        }

    if case_id == "performance_returns":
        # Inject a factsheet so the CLI row can expect factsheet_redirect.
        fake = {
            "schemes": [
                {
                    "scheme_id": "hdfc-small-cap-fund-direct-growth",
                    "scheme_name": "HDFC Small Cap Fund - Direct Growth",
                    "factsheet_url": "https://example.com/small-cap-factsheet.pdf",
                    "last_updated": "2026-12-03",
                    "source_url": (
                        "https://groww.in/mutual-funds/"
                        "hdfc-small-cap-fund-direct-growth"
                    ),
                }
            ]
        }
        monkeypatch.setattr(
            "src.guardrails.advice.config.load_manifest", lambda: fake
        )

    kwargs = {"produce_fn": produce_fn}
    if case_id != "pii_pan":
        kwargs["classify_fn"] = lambda q, _c=case: _classify_for(_c)
    if case_id == "factual_expense":
        kwargs["retrieve_fn"] = lambda q, resolution, store=None: [CHUNK]

    payload = ask(case["query"], **kwargs)
    assert payload["type"] == case["expected_type"]
    if case["generator_called"]:
        assert produce_calls, "generator should have been called"
    else:
        assert produce_calls == [], "generator must not be called"
