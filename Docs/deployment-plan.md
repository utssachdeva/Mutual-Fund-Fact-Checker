# Deployment Plan — FundFacts (Vercel + Railway)

This document outlines the end-to-end plan to deploy **FundFacts** using **Vercel** (Frontend) and **Railway** (Backend), while keeping **Groq** for LLM inference and **GitHub Actions** for scheduled daily data refreshes.

---

## 1. Target Architecture

Currently, FundFacts is a monolithic **Streamlit** app (`src/ui/app.py`) that calls `src.rag.pipeline.ask()` directly. To deploy cleanly across **Vercel** (static/edge frontend) and **Railway** (Python backend), we decouple the UI from the RAG engine via a thin **FastAPI** layer:

```text
┌─────────────────────────────┐         HTTPS (JSON)         ┌───────────────────────────────────┐
│     Vercel (Frontend)       │ ───────────────────────────► │        Railway (Backend)          │
│  React / Next.js SPA        │ ◄─────────────────────────── │  FastAPI + Uvicorn                │
│  • Disclaimer bar           │    /api/ask, /api/meta,      │  • src/rag/pipeline.py            │
│  • Query input & examples   │    /api/refresh, /health     │  • ChromaDB (data/index/)         │
│  • Factual / Refusal cards  │                              │  • BAAI/bge-small-en-v1.5 (CPU)   │
│  • Refresh Data trigger     │                              └───────────┬───────────────────────┘
└─────────────────────────────┘                                          │
                                                                         ▼
                                                             ┌───────────────────────────────────┐
                                                             │   Groq API (openai/gpt-oss-120b)  │
                                                             └───────────────────────────────────┘

┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│  GitHub Actions (.github/workflows/refresh-data.yml)                                           │
│  Runs daily at 10:30 AM IST → ingests Groww pages → rebuilds data/index/ → pushes to main      │
│  → Railway auto-redeploys with the updated corpus                                              │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Free-Tier Constraints & Key Design Decisions

| Concern | Impact on This Project | Mitigation |
| --- | --- | --- |
| **PyTorch + `sentence-transformers` image size & RAM** | Default `pip install sentence-transformers` pulls CUDA-enabled PyTorch (~2.5 GB+), causing slow builds and high memory usage on Railway. | Install **CPU-only PyTorch** in the `Dockerfile` (`--index-url https://download.pytorch.org/whl/cpu`) and pre-download `BAAI/bge-small-en-v1.5` during Docker build so startup is fast and deterministic. |
| **Railway Free / Trial Tier Limits** | Railway's free tier provides limited monthly credit and sleeps/stops if exhausted. | Keep the backend lightweight (1 Uvicorn worker), warm the embedder once on startup, and avoid running heavy local ingestion on Railway—use GitHub Actions (`GITHUB_TOKEN` + `GITHUB_REPO`) for refreshes. |
| **CORS** | Browser requests from `https://<your-app>.vercel.app` to `https://<your-api>.up.railway.app` require CORS headers. | Configure FastAPI `CORSMiddleware` with an `ALLOWED_ORIGINS` environment variable. |
| **Statelessness & Privacy** | No query text or PII may be logged or stored. | Disable request body logging in Uvicorn/FastAPI; keep all PII redaction inside `src/guardrails/pii.py`. |

---

## 3. Repository Restructuring Plan

Add two lightweight directories without breaking the existing Streamlit app or pytest suite:

```text
Mutual Fund/
├── src/
│   ├── api/                 # NEW: FastAPI backend for Railway
│   │   ├── __init__.py
│   │   └── main.py
│   ├── guardrails/          # Existing
│   ├── ingest/              # Existing
│   ├── rag/                 # Existing
│   └── ui/                  # Existing Streamlit UI (kept for local dev)
├── frontend/                # NEW: Vite + React (or Next.js) app for Vercel
│   ├── package.json
│   ├── index.html
│   └── src/
├── data/                    # Existing corpus + ChromaDB index (committed)
├── Dockerfile               # NEW: Backend container for Railway
├── .dockerignore            # NEW
├── railway.toml             # NEW: Railway build/start config
└── requirements.txt         # Updated with fastapi + uvicorn
```

---

## 4. Phase-by-Phase Implementation & Deployment

### Phase 1: Build the FastAPI Backend (`src/api/main.py`)

1. Add `fastapi>=0.115` and `uvicorn[standard]>=0.32` to `requirements.txt`.
2. Create `src/api/main.py` exposing four endpoints:
   - `GET /health` — Returns `{"status": "ok"}` for Railway healthchecks.
   - `GET /api/meta` — Returns `last_updated` (from `config.manifest_last_updated()`), `disclaimer`, allowlisted schemes, and the 3 example questions.
   - `POST /api/ask` — Accepts `{"query": "..."}`, calls `src.rag.pipeline.ask(query, store=store)`, and returns the structured response (`answer`, `citation_url`, `last_updated`, `intent`, `visual_kind`, etc.).
   - `POST /api/refresh` — Calls `src.ingest.scheduler.trigger_refresh()`. In production on Railway, configure `GITHUB_TOKEN` and `GITHUB_REPO` so this dispatches `.github/workflows/refresh-data.yml` instead of running heavy scraping inside the API container.
3. Use FastAPI's `lifespan` hook to eagerly load `get_embedding_model()`, `get_client()`, and `get_vector_store()` once at boot (mirroring `src/ui/app.py`).
4. Configure `CORSMiddleware` using `ALLOWED_ORIGINS` (comma-separated list of Vercel production & preview URLs + `http://localhost:5173`).

---

### Phase 2: Containerize the Backend for Railway

1. Create `.dockerignore` to exclude `.venv`, `.git`, `frontend`, `tests`, `.env`, and `__pycache__`.
2. Create a `Dockerfile` at the repo root:
   - Base image: `python:3.12-slim`
   - Install CPU-only PyTorch first (`pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu`)
   - Install `requirements.txt`
   - Pre-cache the `BAAI/bge-small-en-v1.5` Hugging Face model during build so cold starts don't re-download weights on every deploy
   - Copy `src/` and `data/`
   - Run `python -m src.ingest.index` during the image build (Chroma under `data/index/` is gitignored, so the image must rebuild vectors from `chunks.jsonl`)
   - Start command: `uvicorn src.api.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1`
3. Create `railway.toml`:
   - `builder = "DOCKERFILE"`
   - `healthcheckPath = "/health"`
   - `healthcheckTimeout = 120`

---

### Phase 3: Build the Frontend for Vercel (`frontend/`)

1. Scaffold a lightweight **Vite + React + TypeScript** (or **Next.js**) app inside `frontend/`.
2. Replicate the exact FundFacts UI & compliance elements from `src/ui/app.py` and `src/ui/components.py`:
   - Persistent top disclaimer bar: `Facts-only. No investment advice.`
   - Header + `Last updated from sources: YYYY-MM-DD` metadata + **Refresh Data** button
   - Query input form with privacy microcopy: *"Do not paste PAN, Aadhaar, account numbers, OTPs, email, or phone."*
   - Three clickable example question chips
   - Distinct response cards for:
     - **Factual answer** (≤3 sentences + 1 allowlisted source link + last-updated footer)
     - **Advisory / Out-of-scope refusal** (with AMFI/SEBI educational link)
     - **Factsheet redirect** (for performance/returns queries)
     - **Insufficient context**
   - Footer listing the 5 allowlisted HDFC Direct Growth schemes
3. Read the backend URL from `VITE_API_BASE_URL` (or `NEXT_PUBLIC_API_BASE_URL`).

---

### Phase 4: Deploy Backend on Railway

1. Push the repository to **GitHub**.
2. Go to [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub repo** → select your repository.
3. Railway will automatically detect `Dockerfile` and `railway.toml`.
4. In **Variables**, add:
   - `LLM_PROVIDER=groq`
   - `LLM_MODEL=openai/gpt-oss-120b`
   - `LLM_TEMPERATURE=0.1`
   - `GROQ_API_KEY=<your-groq-key>`
   - `EMBEDDING_MODEL=BAAI/bge-small-en-v1.5`
   - `EMBEDDING_QUERY_INSTRUCTION=true`
   - `MIN_RETRIEVAL_SCORE=0.55`
   - `ALLOWED_ORIGINS=https://<your-vercel-domain>.vercel.app`
   - `GITHUB_TOKEN=<fine-grained PAT with actions:write>` *(for UI Refresh Data button)*
   - `GITHUB_REPO=<owner>/<repo>`
5. In **Settings → Networking**, click **Generate Domain** to get your public backend URL (e.g., `https://fundfacts-api.up.railway.app`).
6. Verify `GET https://fundfacts-api.up.railway.app/health` returns `{"status": "ok"}`.

---

### Phase 5: Deploy Frontend on Vercel

1. Go to [vercel.com](https://vercel.com) → **Add New Project** → import the same GitHub repository.
2. Set **Root Directory** to `frontend`.
3. Add Environment Variable:
   - `VITE_API_BASE_URL=https://fundfacts-api.up.railway.app` *(or `NEXT_PUBLIC_API_BASE_URL` if using Next.js)*
4. Click **Deploy**.
5. Copy the resulting Vercel production URL (`https://<your-app>.vercel.app`) and update `ALLOWED_ORIGINS` in Railway so CORS permits requests from Vercel.

---

### Phase 6: Automated Daily Data Refresh

Your existing `.github/workflows/refresh-data.yml` already runs daily at **10:30 AM IST** (`0 5 * * *` UTC) and commits updated `data/raw`, `data/processed`, `data/manifest.json`, and `data/index` to `main`.

- **Auto-deploy flow:** When GitHub Actions pushes updated `data/` to `main`, Railway automatically triggers a redeploy with the fresh ChromaDB index.
- **On-demand flow:** Clicking **Refresh Data** in the Vercel UI calls `POST /api/refresh` on Railway → dispatches `refresh-data.yml` on GitHub Actions → pushes updated `data/` → Railway redeploys automatically.
- **Tip:** In Vercel **Settings → Git → Ignored Build Step**, ignore commits that only touch `data/` or `src/` so daily data refreshes don't trigger unnecessary Vercel frontend rebuilds.

---

## 5. Verification & Smoke Test Checklist

After both services are live, verify the following end-to-end from the Vercel URL:

- [ ] **Health & Metadata:** Page loads without CORS errors and displays `Last updated from sources: YYYY-MM-DD`.
- [ ] **Factual Query:** Ask *"What is the expense ratio of HDFC Large Cap Fund – Direct Growth?"* → returns ≤3 sentences, 1 Groww source link, and date footer.
- [ ] **Advisory Refusal:** Ask *"Should I invest in HDFC Mid Cap Fund?"* → returns refusal card with AMFI/SEBI educational link.
- [ ] **PII Gate:** Enter a dummy PAN (`ABCDE1234F`) → blocked immediately before any LLM call; verify Railway logs contain no raw PII.
- [ ] **Out-of-Scope Query:** Ask about a non-HDFC fund → refused cleanly.
- [ ] **Refresh Data Button:** Click **Refresh Data** → triggers GitHub Actions `workflow_dispatch` and returns a link to the workflow run.
- [ ] **Existing Tests:** Run `python -m pytest -v` locally to confirm zero regressions in the core RAG pipeline.
