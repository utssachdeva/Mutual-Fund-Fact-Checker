"""PII gate: block identifiers; prove the LLM client is never called."""

from __future__ import annotations

import src.rag.classifier as classifier_mod
import src.rag.llm as llm_mod
from src.guardrails.advice import pii_refusal
from src.guardrails.pii import contains_pii, scan_pii
from src.rag.pipeline import ask


def test_clean_query_passes():
    result = scan_pii(
        "What is the expense ratio of HDFC Large Cap Fund – Direct Growth?"
    )
    assert result.blocked is False
    assert result.kinds == ()
    assert contains_pii("What is the exit load for HDFC Mid Cap?") is False


def test_pan_blocked():
    result = scan_pii("My PAN is ABCDE1234F, what is the exit load?")
    assert result.blocked is True
    assert "pan" in result.kinds


def test_aadhaar_blocked():
    result = scan_pii("Aadhaar 1234 5678 9012 please check SIP")
    assert result.blocked is True
    assert "aadhaar" in result.kinds


def test_phone_and_email_blocked():
    assert "phone" in scan_pii("Call me at 9876543210 about this fund").kinds
    assert "email" in scan_pii("Mail facts to user@example.com").kinds


def test_otp_and_account_blocked():
    assert "otp" in scan_pii("OTP 482913 for login").kinds
    assert "account" in scan_pii("Account 123456789012 is mine").kinds


def test_pii_refusal_template_has_no_raw_identifiers():
    payload = pii_refusal()
    assert payload["type"] == "refusal"
    assert "PAN" in payload["text"]
    assert "ABCDE1234F" not in payload["text"]
    assert payload["disclaimer"] == "Facts-only. No investment advice."


def test_pipeline_pii_never_calls_llm_client(monkeypatch):
    """Phase 3 Task 7: PII cases must show the LLM client was not called."""
    llm_calls: list[str] = []

    def boom_client():
        llm_calls.append("get_client")
        raise AssertionError("LLM client must not be constructed for PII")

    def boom_json(**kwargs):
        llm_calls.append("chat_json")
        raise AssertionError("chat_json must not run for PII")

    def boom_text(**kwargs):
        llm_calls.append("chat_text")
        raise AssertionError("chat_text must not run for PII")

    def boom_complete(system: str, user: str) -> str:
        llm_calls.append("classifier_complete")
        raise AssertionError("classifier complete must not run for PII")

    monkeypatch.setattr(llm_mod, "get_client", boom_client)
    monkeypatch.setattr(llm_mod, "chat_json", boom_json)
    monkeypatch.setattr(llm_mod, "chat_text", boom_text)
    monkeypatch.setattr(classifier_mod, "_default_complete", boom_complete)

    for query in (
        "My PAN is ABCDE1234F, what is the exit load?",
        "Aadhaar 1234 5678 9012 and SIP amount?",
        "OTP 482913 — what is expense ratio?",
        "Email me at user@example.com the exit load",
        "Call 9876543210 about HDFC Mid Cap",
    ):
        payload = ask(query)
        assert payload["type"] == "refusal"
        assert "ABCDE1234F" not in payload["text"]
        assert "1234 5678 9012" not in payload["text"]
        assert "user@example.com" not in payload["text"]
        assert "9876543210" not in payload["text"]

    assert llm_calls == []
