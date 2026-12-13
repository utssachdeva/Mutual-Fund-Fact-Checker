# FundFacts — Mutual Fund FAQ Assistant

> **Facts-only. No investment advice.**

A lightweight, facts-only Retrieval-Augmented Generation (RAG) assistant for five **HDFC Mutual Fund (Direct – Growth)** schemes. Every factual answer is capped at 3 sentences, grounded strictly in retrieved scheme chunks, and paired with exactly one allowlisted source link and a `Last updated from sources: YYYY-MM-DD` footer.

---

## Selected AMC and Schemes

**AMC:** HDFC Mutual Fund (Direct Plan – Growth)  
**Curated public sources:** Official Groww scheme pages (plus AMFI / SEBI investor-education links for advisory refusals).

| Scheme | Source URL |
| --- | --- |
| HDFC Mid Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |
| HDFC Small Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| HDFC Large Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| HDFC Silver ETF FoF – Direct Growth | https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth |
| HDFC Multi Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth |

---

## Setup

### 1. Create a virtual environment and install dependencies

```bash
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure environment variables

Copy `.env.example` to `.env` and set your API key locally (never commit `.env`):

```bash
copy .env.example .env   # Windows
# cp .env.example .env   # macOS / Linux
```

Key environment variables:

- `LLM_PROVIDER=groq`
- `LLM_MODEL=openai/gpt-oss-120b`
- `GROQ_API_KEY` — set in your local `.env` (never committed)
- `EMBEDDING_MODEL=BAAI/bge-small-en-v1.5` (local CPU embeddings; separate from the chat model)

### 3. Ingest and index the corpus

```bash
python -m src.ingest                # fetch snapshots, extract fields, build 50 chunks
# or reuse existing raw snapshots:
# python -m src.ingest --skip-fetch

python -m src.ingest.index --smoke  # embed chunks into data/index/ with bge-small
```

### 4. Run the UI

```bash
streamlit run src/ui/app.py
```

The UI is stateless: it calls `src.rag.pipeline.ask(query)` directly, stores no user accounts or chat history, and writes no query text to disk.

### 5. Automated & On-Demand Data Refresh (Scheduler)

- **Daily GitHub Actions schedule**: `.github/workflows/refresh-data.yml` runs automatically every day at **10:30 AM IST** (`cron: '0 5 * * *'` UTC), executes `python -m src.ingest` and `python -m src.ingest.index --smoke`, and commits updated corpus artifacts only when changes are detected.
- **Manual / UI trigger**: Click **Refresh Data** in the Streamlit UI to initiate a refresh on demand:
  - When `GITHUB_TOKEN` (with `actions:write` permission) and `GITHUB_REPO` (`owner/repo`) are set in `.env`, the button dispatches `.github/workflows/refresh-data.yml` via GitHub Actions `workflow_dispatch`.
  - When those variables are unset, the button falls back to running local `src.ingest` and `src.ingest.index` directly and clears the cached vector store.

### 6. Run tests

```bash
python -m pytest -v
```

---

## Architecture Overview

FundFacts separates **offline ingestion** from the **online Q&A pipeline** so that deterministic code—not the LLM—owns PII blocking, citations, dates, sentence caps, and refusal decisions:

1. **Offline ingest (`src/ingest/`)**: Snapshots the 5 Groww scheme pages (`fetch.py`), deterministically parses structured fields and curated narrative sections (`extract.py`), creates 50 scheme-scoped chunks (`chunk.py`: 30 primary + 20 secondary), and embeds them into Chroma (`index.py`) using `BAAI/bge-small-en-v1.5`.
2. **Online pipeline (`src/rag/pipeline.py`)**:
   - **PII gate (`src/guardrails/pii.py`)**: Regex gate blocks PAN, Aadhaar, account numbers, OTPs, emails, and phones before any LLM call and without logging raw matches.
   - **Structured classifier (`src/rag/classifier.py`)**: Fast rule pre-check for obvious advice/comparisons, followed by a closed-enum JSON call on Groq (`openai/gpt-oss-120b`) to classify `factual`, `advisory`, `performance`, or `out_of_scope` and resolve `scheme_id` + `attribute`.
   - **Scheme resolver & retriever (`src/rag/resolver.py`, `src/rag/retriever.py`)**: Enforces mandatory `scheme_id` metadata filtering, prefers primary attribute chunks over secondary narrative, and applies a cosine confidence gate (`MIN_RETRIEVAL_SCORE=0.55`).
   - **Grounded generator & formatter (`src/rag/generator.py`, `src/rag/formatter.py`)**: Generates ≤3 factual sentences from retrieved chunk text only; deterministic code overwrites `citation_url` and `last_updated` from chunk metadata and rejects ungrounded numbers or advice language.
3. **Minimal UI (`src/ui/app.py`, `src/ui/components.py`)**: Single-page Streamlit interface with a persistent disclaimer bar, three clickable example questions, privacy microcopy, and distinct visual cards for factual answers, refusals, factsheet redirects, and insufficient context.

See full design documents:
- [Docs/problemStatement.md](Docs/problemStatement.md)
- [Docs/architecture.md](Docs/architecture.md)
- [Docs/implementation-plan.md](Docs/implementation-plan.md)

---

## Known Limitations

- **Curated scope only**: Covers only the 5 allowlisted HDFC Direct Growth schemes; other schemes or AMCs are refused.
- **No investment advice or comparisons**: Advisory questions (“Should I invest?”) and multi-scheme comparisons (“Which fund is better?”) are refused with an AMFI/SEBI educational link.
- **No return calculations**: Performance/CAGR queries are never computed; they redirect to the official factsheet when available in `data/manifest.json` (or refuse cleanly when the snapshot does not carry a factsheet URL).
- **Unavailable fields are not guessed**: Fields marked `unavailable` in the Groww snapshots (such as `lock_in`, `factsheet_url`, and `statements`) return an insufficient-context refusal rather than drawing from model memory.
- **Snapshot freshness**: Facts reflect the latest ingest run (`Last updated from sources: YYYY-MM-DD`); re-run `python -m src.ingest` and `python -m src.ingest.index` to refresh.

---

## Disclaimer

> Facts-only. No investment advice.
