"""FundFacts — Minimal Streamlit UI wired to `src.rag.pipeline.ask`.

Run from the repository root:
    streamlit run src/ui/app.py

Stores nothing about the user and writes no query text to disk.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

# Ensure `src` is importable when invoked as `streamlit run src/ui/app.py`.
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

from src import config
from src.ingest.scheduler import trigger_refresh
from src.rag.embeddings import get_embedding_model
from src.rag.llm import LLMError, get_client
from src.rag.pipeline import ask
from src.rag.vectorstore import VectorStore, get_vector_store
from src.ui.components import (
    CSS,
    EXAMPLE_QUESTIONS,
    classify_visual_kind,
    render_allowlist_footer,
    render_disclaimer_bar,
    render_header,
    render_idle_card,
    render_refresh_meta,
    render_refresh_status,
    render_response_card,
)


@st.cache_resource(show_spinner="Loading local search index…")
def _get_vector_store() -> VectorStore:
    # Warm up the local BGE embedder and Chroma index once per server lifecycle
    # so the user's first query does not pay the cold-start model load penalty.
    get_embedding_model()
    try:
        get_client()
    except LLMError:
        pass
    return get_vector_store()


def _run_query(query: str) -> dict[str, Any]:
    store = _get_vector_store()
    return ask(query, store=store)


def main() -> None:
    st.set_page_config(
        page_title="FundFacts — HDFC Scheme Facts Assistant",
        page_icon="📘",
        layout="centered",
        initial_sidebar_state="collapsed",
    )

    st.html(CSS)
    st.html(render_disclaimer_bar())
    st.html(render_header())

    # Eagerly warm the cached embedder + vector store on initial app boot.
    _get_vector_store()

    if "query_input" not in st.session_state:
        st.session_state["query_input"] = ""
    if "last_response" not in st.session_state:
        st.session_state["last_response"] = None
    if "refresh_result" not in st.session_state:
        st.session_state["refresh_result"] = None

    col_meta, col_refresh = st.columns([3, 1], vertical_alignment="center")
    with col_meta:
        st.html(render_refresh_meta(config.manifest_last_updated()))
    with col_refresh:
        if st.button("Refresh Data", key="refresh_data_btn", use_container_width=True):
            with st.spinner("Initiating data refresh…"):
                result = trigger_refresh()
                st.session_state["refresh_result"] = result
                if result.ok and result.mode == "local":
                    _get_vector_store.clear()

    refresh_result = st.session_state["refresh_result"]
    if refresh_result is not None:
        st.html(
            render_refresh_status(
                ok=refresh_result.ok,
                message=refresh_result.message,
                actions_url=refresh_result.actions_url,
            )
        )

    pending_query: str | None = None

    with st.form("query_form", clear_on_submit=False):
        col_input, col_btn = st.columns([4, 1], vertical_alignment="bottom")
        with col_input:
            typed = st.text_input(
                "Ask a scheme fact",
                key="query_input",
                placeholder="e.g. What is the expense ratio of HDFC Large Cap Fund – Direct Growth?",
            )
        with col_btn:
            submitted = st.form_submit_button("Ask Fact", use_container_width=True)
        st.html(
            '<p class="ff-privacy-hint">'
            "Do not paste PAN, Aadhaar, account numbers, OTPs, email, or phone."
            "</p>"
        )

    if submitted:
        pending_query = typed

    st.html('<span class="ff-section-label">Example questions</span>')
    for idx, example in enumerate(EXAMPLE_QUESTIONS):
        if st.button(example, key=f"example_{idx}", use_container_width=True):
            pending_query = example

    if pending_query is not None:
        with st.spinner("Retrieving verified scheme facts…"):
            st.session_state["last_response"] = _run_query(pending_query)

    response = st.session_state["last_response"]
    if response is None:
        st.html(render_idle_card())
    else:
        st.html(render_response_card(response))
        if classify_visual_kind(response) == "insufficient":
            if st.button("Clear Query", key="clear_query_btn"):
                st.session_state["last_response"] = None
                st.rerun()

    active_url = (
        response.get("citation_url")
        if response and response.get("type") == "answer"
        else None
    )
    st.html(render_allowlist_footer(active_url=active_url))


if __name__ == "__main__":
    main()
