"""Unit tests for the FastAPI backend (`src/api/main.py`)."""

from __future__ import annotations

from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api import main as api_main
from src.ingest.scheduler import RefreshResult


def _client() -> TestClient:
    return TestClient(api_main.app)


def test_health_endpoint() -> None:
    with patch.object(api_main, "_get_store", return_value=object()):
        with _client() as client:
            res = client.get("/health")
            assert res.status_code == 200
            assert res.json() == {"status": "ok"}


def test_meta_endpoint() -> None:
    with patch.object(api_main, "_get_store", return_value=object()):
        with _client() as client:
            res = client.get("/api/meta")
            assert res.status_code == 200
            body = res.json()
            assert "disclaimer" in body
            assert len(body["example_questions"]) == 3
            assert len(body["schemes"]) == 5


def test_ask_endpoint_wraps_pipeline() -> None:
    fake_response = {
        "type": "answer",
        "text": "The expense ratio is 0.99%.",
        "citation_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
        "last_updated": "2026-01-01",
    }
    with (
        patch.object(api_main, "_get_store", return_value=object()),
        patch.object(api_main, "ask", return_value=fake_response) as mock_ask,
    ):
        with _client() as client:
            res = client.post(
                "/api/ask",
                json={"query": "What is the expense ratio of HDFC Large Cap Fund?"},
            )
            assert res.status_code == 200
            body = res.json()
            assert body["text"] == fake_response["text"]
            assert body["visual_kind"] == "answer"
            mock_ask.assert_called_once()


def test_ask_endpoint_maps_empty_index_to_503() -> None:
    with (
        patch.object(api_main, "_get_store", return_value=object()),
        patch.object(
            api_main,
            "ask",
            side_effect=RuntimeError("Vector index is empty"),
        ),
    ):
        with _client() as client:
            res = client.post(
                "/api/ask",
                json={"query": "What is the expense ratio of HDFC Large Cap Fund?"},
            )
            assert res.status_code == 503
            assert "index" in res.json()["detail"].lower()


def test_refresh_endpoint() -> None:
    fake_result = RefreshResult(
        ok=True,
        mode="github_actions",
        message="GitHub Actions refresh workflow triggered.",
        actions_url="https://github.com/owner/repo/actions/workflows/refresh-data.yml",
        last_updated="2026-01-01",
    )
    with (
        patch.object(api_main, "_get_store", return_value=object()),
        patch.object(api_main, "trigger_refresh", return_value=fake_result),
    ):
        with _client() as client:
            res = client.post("/api/refresh")
            assert res.status_code == 200
            body = res.json()
            assert body["ok"] is True
            assert body["mode"] == "github_actions"
