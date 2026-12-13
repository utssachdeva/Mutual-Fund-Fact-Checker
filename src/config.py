"""Paths, model settings, and the scheme allowlist.

Importing this module does not require API keys. Model names stay empty until
a local .env is created from .env.example.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
INDEX_DIR = DATA_DIR / "index"
MANIFEST_PATH = DATA_DIR / "manifest.json"

DISCLAIMER = "Facts-only. No investment advice."

AMFI_EDUCATION_URL = (
    "https://www.amfiindia.com/investor/knowledge-center-info"
    "?zoneName=IntroductionMutualFunds"
)
SEBI_EDUCATION_URL = "https://investor.sebi.gov.in/"

# Closed set the classifier is allowed to return. Phase 3 rejects anything else.
ATTRIBUTES = (
    "expense_ratio",
    "exit_load",
    "min_sip",
    "lock_in",
    "riskometer",
    "benchmark",
    "category",
    "statements",
)

# Extracted in Phase 1. min_investment is stored, but questions about it
# resolve to the min_sip attribute when a scheme has no separate SIP field.
COVERAGE_FIELDS = ATTRIBUTES + ("min_investment",)


def _load_env_file(path: Path) -> None:
    """Load KEY=VALUE pairs. python-dotenv is used when it is installed."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        load_dotenv = None

    if load_dotenv is not None:
        load_dotenv(path)
        return

    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _optional(name: str) -> str | None:
    value = os.getenv(name, "").strip()
    return value or None


def _float_or_none(name: str) -> float | None:
    value = _optional(name)
    if value is None:
        return None
    return float(value)


_load_env_file(ROOT / ".env")

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "").strip()
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.1"))
# Groq (OpenAI-compatible). Prefer GROQ_API_KEY; LLM_API_KEY is a generic alias.
LLM_API_KEY = _optional("GROQ_API_KEY") or _optional("LLM_API_KEY")
LLM_BASE_URL = _optional("LLM_BASE_URL")
# Cap completion size so each call stays small under 8K TPM / 200K TPD.
# gpt-oss is a reasoning model: hidden reasoning tokens count against max_tokens,
# so caps below ~512 truncate the JSON / answer and the classifier falls back to out_of_scope.
LLM_MAX_TOKENS_CLASSIFY = int(os.getenv("LLM_MAX_TOKENS_CLASSIFY", "512"))
LLM_MAX_TOKENS_GENERATE = int(os.getenv("LLM_MAX_TOKENS_GENERATE", "512"))
# Reasoning effort for reasoning-capable models (e.g. openai/gpt-oss-120b on Groq).
# "low" cuts latency ~2x and avoids long hidden reasoning chains.
LLM_REASONING_EFFORT = _optional("LLM_REASONING_EFFORT") or "low"
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "20.0"))
# Max characters of retrieved chunk text sent to the generator.
LLM_CONTEXT_CHARS = int(os.getenv("LLM_CONTEXT_CHARS", "700"))
# Default local embedder for Phase 2. Override in .env if needed; do not use LLM_MODEL.
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"
).strip() or "BAAI/bge-small-en-v1.5"
TOP_K = int(os.getenv("TOP_K", "4"))
# Calibrated on live data/index bands: nonsense~0.48–0.52, good hits≥~0.83.
MIN_RETRIEVAL_SCORE = _float_or_none("MIN_RETRIEVAL_SCORE")
if MIN_RETRIEVAL_SCORE is None and "MIN_RETRIEVAL_SCORE" not in os.environ:
    MIN_RETRIEVAL_SCORE = 0.55
MAX_QUERY_CHARS = int(os.getenv("MAX_QUERY_CHARS", "500"))
EMBEDDING_QUERY_INSTRUCTION = os.getenv(
    "EMBEDDING_QUERY_INSTRUCTION", "true"
).strip().lower() in {"1", "true", "yes", "on"}

# Current processed corpus size (30 primary + 20 secondary). Index build fails if wrong.
EXPECTED_CHUNK_COUNT = int(os.getenv("EXPECTED_CHUNK_COUNT", "50"))

# Optional GitHub Actions dispatch settings for the UI Refresh Data button.
GITHUB_TOKEN = _optional("GITHUB_TOKEN")
GITHUB_REPO = _optional("GITHUB_REPO")
GITHUB_WORKFLOW_ID = _optional("GITHUB_WORKFLOW_ID") or "refresh-data.yml"
GITHUB_REF = _optional("GITHUB_REF") or "main"
REFRESH_COOLDOWN_SECONDS = int(os.getenv("REFRESH_COOLDOWN_SECONDS", "60"))


def load_manifest() -> dict:
    with MANIFEST_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def manifest_last_updated() -> str | None:
    """Return the most recent `last_updated` date string from data/manifest.json."""
    try:
        manifest = load_manifest()
    except (OSError, json.JSONDecodeError):
        return None
    dates = [
        str(scheme["last_updated"])
        for scheme in manifest.get("schemes", [])
        if scheme.get("last_updated")
    ]
    return max(dates) if dates else None


def scheme_allowlist() -> list[dict]:
    """Schemes the assistant is allowed to cite. One entry per Groww URL."""
    manifest = load_manifest()
    schemes = manifest.get("schemes", [])
    seen = set()
    allowlist = []
    for scheme in schemes:
        scheme_id = scheme["scheme_id"]
        source_url = scheme["source_url"]
        if scheme_id in seen:
            raise ValueError(f"Duplicate scheme_id in manifest: {scheme_id}")
        seen.add(scheme_id)
        allowlist.append(
            {
                "scheme_id": scheme_id,
                "scheme_name": scheme["scheme_name"],
                "source_url": source_url,
            }
        )
    return allowlist


def scheme_ids() -> list[str]:
    return [scheme["scheme_id"] for scheme in scheme_allowlist()]
