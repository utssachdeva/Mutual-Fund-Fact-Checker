"""FastAPI backend for FundFacts (Railway deployment).

Wraps `src.rag.pipeline.ask` and `src.ingest.scheduler.trigger_refresh` with
stateless JSON endpoints and CORS support for the Vercel frontend.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src import config
from src.ingest.scheduler import trigger_refresh
from src.rag.embeddings import get_embedding_model
from src.rag.llm import LLMError, get_client
from src.rag.pipeline import ask
from src.rag.vectorstore import VectorStore, get_vector_store
from src.ui.components import EXAMPLE_QUESTIONS, classify_visual_kind

_vector_store: VectorStore | None = None


def _get_store() -> VectorStore:
    global _vector_store
    if _vector_store is None:
        get_embedding_model()
        try:
            get_client()
        except LLMError:
            pass
        _vector_store = get_vector_store()
    return _vector_store


def _reset_store() -> None:
    global _vector_store
    _vector_store = None


def _allowed_origins() -> list[str]:
    raw = os.getenv("ALLOWED_ORIGINS", "").strip()
    if not raw:
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Warm the index in the background so /health stays up even if Chroma
    # is briefly locked by another process (e.g. a leftover Streamlit run).
    import logging
    import threading

    log = logging.getLogger("fundfacts.api")

    def _warm() -> None:
        try:
            _get_store()
            log.info("Vector store warmed")
        except Exception:
            log.exception("Vector store warm-up failed; will retry on first ask")

    threading.Thread(target=_warm, name="ff-warmup", daemon=True).start()
    yield


app = FastAPI(
    title="FundFacts API",
    description="Facts-only Mutual Fund FAQ Assistant API (No investment advice).",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


class AskRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=config.MAX_QUERY_CHARS)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/meta")
def meta() -> dict[str, Any]:
    return {
        "disclaimer": config.DISCLAIMER,
        "last_updated": config.manifest_last_updated(),
        "example_questions": list(EXAMPLE_QUESTIONS),
        "schemes": config.scheme_allowlist(),
        "max_query_chars": config.MAX_QUERY_CHARS,
    }


@app.post("/api/ask")
def ask_endpoint(payload: AskRequest) -> dict[str, Any]:
    store = _get_store()
    response = ask(payload.query, store=store)
    return {
        **response,
        "visual_kind": classify_visual_kind(response),
    }


@app.post("/api/refresh")
def refresh_endpoint() -> dict[str, Any]:
    result = trigger_refresh()
    if result.ok and result.mode == "local":
        _reset_store()
    return {
        "ok": result.ok,
        "mode": result.mode,
        "message": result.message,
        "actions_url": result.actions_url,
        "last_updated": result.last_updated,
    }
