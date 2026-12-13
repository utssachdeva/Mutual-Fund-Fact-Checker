"""Unit tests for Phase 6 automated & on-demand data refresh scheduler."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx

from src import config
from src.ingest import scheduler
from src.ui.components import render_refresh_meta, render_refresh_status


def test_github_workflow_schedule_and_dispatch():
    workflow_path = config.ROOT / ".github" / "workflows" / "refresh-data.yml"
    assert workflow_path.is_file()
    content = workflow_path.read_text(encoding="utf-8")
    # 05:00 UTC = 10:30 AM IST daily
    assert "0 5 * * *" in content
    assert "workflow_dispatch:" in content
    assert "contents: write" in content
    assert "python -m src.ingest" in content
    assert "python -m src.ingest.index" in content


def test_dispatch_github_workflow_success():
    mock_resp = MagicMock(status_code=204)
    with patch("src.ingest.scheduler.httpx.post", return_value=mock_resp) as mock_post:
        result = scheduler.dispatch_github_workflow(
            token="ghp_testtoken",
            repo="octocat/fundfacts",
            workflow_id="refresh-data.yml",
            ref="main",
        )
    assert result.ok is True
    assert result.mode == "github_actions"
    assert result.actions_url == "https://github.com/octocat/fundfacts/actions/workflows/refresh-data.yml"
    mock_post.assert_called_once()
    call_url = mock_post.call_args.args[0]
    assert call_url == "https://api.github.com/repos/octocat/fundfacts/actions/workflows/refresh-data.yml/dispatches"


def test_dispatch_github_workflow_auth_error():
    mock_resp = MagicMock(status_code=403)
    with patch("src.ingest.scheduler.httpx.post", return_value=mock_resp):
        result = scheduler.dispatch_github_workflow(
            token="bad_token",
            repo="octocat/fundfacts",
        )
    assert result.ok is False
    assert result.mode == "error"
    assert "GITHUB_TOKEN" in result.message


def test_dispatch_github_workflow_network_error():
    with patch(
        "src.ingest.scheduler.httpx.post",
        side_effect=httpx.ConnectError("connection failed"),
    ):
        result = scheduler.dispatch_github_workflow(
            token="ghp_testtoken",
            repo="octocat/fundfacts",
        )
    assert result.ok is False
    assert result.mode == "error"
    assert "GitHub Actions API" in result.message


def test_trigger_refresh_uses_github_actions_and_enforces_cooldown():
    scheduler.reset_cooldown()
    mock_resp = MagicMock(status_code=204)
    with patch("src.ingest.scheduler.httpx.post", return_value=mock_resp):
        first = scheduler.trigger_refresh(
            token="ghp_testtoken",
            repo="octocat/fundfacts",
            cooldown_seconds=60,
        )
        second = scheduler.trigger_refresh(
            token="ghp_testtoken",
            repo="octocat/fundfacts",
            cooldown_seconds=60,
        )
    assert first.ok is True
    assert first.mode == "github_actions"
    assert second.ok is False
    assert second.mode == "cooldown"


def test_trigger_refresh_falls_back_to_local_when_github_unconfigured():
    scheduler.reset_cooldown()
    with patch("src.ingest.scheduler.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        result = scheduler.trigger_refresh(token="", repo="", cooldown_seconds=0)
    assert result.ok is True
    assert result.mode == "local"
    assert mock_run.call_count == 2


def test_ui_refresh_helpers_render_safely():
    meta_html = render_refresh_meta("2026-12-12")
    assert "2026-12-12" in meta_html
    assert "10:30 AM IST" in meta_html

    ok_html = render_refresh_status(
        ok=True,
        message="Workflow triggered",
        actions_url="https://github.com/octocat/fundfacts/actions/workflows/refresh-data.yml",
    )
    assert "ff-refresh-ok" in ok_html
    assert "View GitHub Actions" in ok_html

    err_html = render_refresh_status(
        ok=False,
        message="<script>bad</script>",
        actions_url="javascript:alert(1)",
    )
    assert "ff-refresh-err" in err_html
    assert "<script>" not in err_html
    assert "javascript:" not in err_html
