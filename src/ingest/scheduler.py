"""On-demand data refresh trigger for the FundFacts scheduler.

Dispatches `.github/workflows/refresh-data.yml` via the GitHub Actions REST API
when `GITHUB_TOKEN` and `GITHUB_REPO` are configured; otherwise falls back to
running the local offline ingest + index pipeline.
"""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Literal

import httpx

from src import config

RefreshMode = Literal["github_actions", "local", "cooldown", "error"]

_REFRESH_LOCK = threading.Lock()
_LAST_TRIGGER_TS: float = 0.0


@dataclass(frozen=True)
class RefreshResult:
    ok: bool
    mode: RefreshMode
    message: str
    actions_url: str | None = None
    last_updated: str | None = None


def reset_cooldown() -> None:
    """Reset the in-process cooldown timer (intended for tests)."""
    global _LAST_TRIGGER_TS
    _LAST_TRIGGER_TS = 0.0


def dispatch_github_workflow(
    *,
    token: str,
    repo: str,
    workflow_id: str = "refresh-data.yml",
    ref: str = "main",
    timeout: float = 15.0,
) -> RefreshResult:
    """Trigger the GitHub Actions refresh workflow via `workflow_dispatch`."""
    url = (
        f"https://api.github.com/repos/{repo}/actions/workflows/"
        f"{workflow_id}/dispatches"
    )
    actions_url = f"https://github.com/{repo}/actions/workflows/{workflow_id}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        response = httpx.post(
            url,
            headers=headers,
            json={"ref": ref},
            timeout=timeout,
        )
    except httpx.HTTPError as exc:
        return RefreshResult(
            ok=False,
            mode="error",
            message=f"Could not reach GitHub Actions API: {exc}",
            actions_url=actions_url,
            last_updated=config.manifest_last_updated(),
        )

    if response.status_code in {200, 201, 204}:
        return RefreshResult(
            ok=True,
            mode="github_actions",
            message=(
                "GitHub Actions refresh workflow triggered. "
                "Updated scheme data will be committed once the run finishes."
            ),
            actions_url=actions_url,
            last_updated=config.manifest_last_updated(),
        )

    if response.status_code in {401, 403}:
        return RefreshResult(
            ok=False,
            mode="error",
            message=(
                "GitHub Actions rejected the request (check GITHUB_TOKEN "
                "permissions: actions:write is required)."
            ),
            actions_url=actions_url,
            last_updated=config.manifest_last_updated(),
        )

    return RefreshResult(
        ok=False,
        mode="error",
        message=(
            f"GitHub Actions dispatch failed with HTTP {response.status_code} "
            f"(verify GITHUB_REPO='{repo}' and workflow '{workflow_id}')."
        ),
        actions_url=actions_url,
        last_updated=config.manifest_last_updated(),
    )


def run_local_refresh(*, timeout: float = 300.0) -> RefreshResult:
    """Run local `src.ingest` and `src.ingest.index` as a fallback."""
    commands = (
        [sys.executable, "-m", "src.ingest"],
        [sys.executable, "-m", "src.ingest.index"],
    )
    for cmd in commands:
        try:
            subprocess.run(
                cmd,
                cwd=config.ROOT,
                check=True,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
            return RefreshResult(
                ok=False,
                mode="error",
                message=f"Local refresh failed while running `{' '.join(cmd[1:])}`: {exc}",
                last_updated=config.manifest_last_updated(),
            )

    updated = config.manifest_last_updated()
    return RefreshResult(
        ok=True,
        mode="local",
        message=(
            f"Local corpus refreshed and re-indexed"
            f"{f' (last updated: {updated})' if updated else ''}."
        ),
        last_updated=updated,
    )


def trigger_refresh(
    *,
    token: str | None = None,
    repo: str | None = None,
    workflow_id: str | None = None,
    ref: str | None = None,
    cooldown_seconds: int | None = None,
) -> RefreshResult:
    """Initiate a data refresh via GitHub Actions if configured, else locally."""
    global _LAST_TRIGGER_TS

    resolved_token = token if token is not None else config.GITHUB_TOKEN
    resolved_repo = repo if repo is not None else config.GITHUB_REPO
    resolved_workflow = workflow_id or config.GITHUB_WORKFLOW_ID
    resolved_ref = ref or config.GITHUB_REF
    cooldown = (
        cooldown_seconds
        if cooldown_seconds is not None
        else config.REFRESH_COOLDOWN_SECONDS
    )

    if not _REFRESH_LOCK.acquire(blocking=False):
        return RefreshResult(
            ok=False,
            mode="cooldown",
            message="A data refresh is already in progress. Please wait a moment.",
            last_updated=config.manifest_last_updated(),
        )

    try:
        now = time.monotonic()
        elapsed = now - _LAST_TRIGGER_TS
        if _LAST_TRIGGER_TS > 0 and elapsed < cooldown:
            remaining = max(1, int(cooldown - elapsed))
            return RefreshResult(
                ok=False,
                mode="cooldown",
                message=(
                    f"Refresh was recently triggered. "
                    f"Please wait {remaining}s before triggering again."
                ),
                last_updated=config.manifest_last_updated(),
            )

        if resolved_token and resolved_repo:
            result = dispatch_github_workflow(
                token=resolved_token,
                repo=resolved_repo,
                workflow_id=resolved_workflow,
                ref=resolved_ref,
            )
        else:
            result = run_local_refresh()

        if result.ok:
            _LAST_TRIGGER_TS = time.monotonic()
        return result
    finally:
        _REFRESH_LOCK.release()
