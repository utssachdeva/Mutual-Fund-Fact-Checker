# 03 — Architecture: Hybrid "Structured-first" RAG

## 1. Principle
Most questions ask for one of ~8 well-defined fields. Pure vector RAG is fragile for numbers (it can retrieve an old TER or the wrong scheme). So we use a **hybrid**:

1. **Structured path (primary).** At ingest, extract each scheme's key facts into a typed JSON record, each field carrying its own `source_url`, `source_excerpt` and `scraped_at`. Questions that map to (scheme, field) are answered from this record. It's deterministic and fast.
2. **RAG path (fallback).** For everything else that's still factual (fund manager details, statement process, "what is a riskometer"), retrieve chunks from the vector store and let the LLM compose ≤3 sentences, strictly from the chunks.
3. **Guardrail layer (always).** Intent routing before, validation after. See `04-GUARDRAILS.md`.

```
User query
   │
   ▼
[PII scrubber] ──(PII found)──► PII warning (no processing, no logging)
   │
   ▼
[Intent router]  rules first, LLM classifier second
   ├─ ADVICE / COMPARE / PREDICT ──► Refusal template + edu link
   ├─ PERFORMANCE ─────────────────► Factsheet redirect template
   ├─ OUT_OF_SCOPE_SCHEME ─────────► Supported-schemes template
   ├─ GREETING / HELP ─────────────► Welcome template
   └─ FACT / PROCESS
          │
          ▼
   [Scheme + field resolver]
          ├─ (scheme, field) found in structured store ──► Template answer
          └─ else ──► [Retriever: Chroma top-k, filtered by scheme]
                          │
                          ▼
                    [LLM composer, temp 0, JSON output]
                          │
                          ▼
             [Answer validator] ──fail──► "Couldn't verify" + best link
                          │ pass
                          ▼
        [Formatter] adds the 1 citation + "Last updated from sources: <date>"
```

## 2. Source policy
The brief requires the 5 Groww URLs **and** says "official sources only (AMC, AMFI, SEBI); no aggregators". Resolve it explicitly:

| Tier | Sources | Role |
|---|---|---|
| **T1 Official** | HDFC MF scheme pages, SID/KIM PDFs, monthly factsheet, TER disclosure page (hdfcfund.com); AMFI (amfiindia.com); SEBI (sebi.gov.in) | Preferred citation |
| **T2 Provided corpus** | The 5 Groww scheme URLs from the brief | Ingested as required; cited only when T1 doesn't hold the fact |
| Never | Blogs, news, other aggregators, Value Research, Moneycontrol, etc. | Not ingested |

- When both tiers hold a fact, cite T1. If T1 and T2 disagree, prefer T1 and log a `source_conflict`.
- The UI must not call Groww "official". Footer copy: "Sources: HDFC Mutual Fund, AMFI, SEBI, and the provided Groww scheme pages."
- The allowlist of citable URLs lives in `backend/app/sources.py`. Claude: **ask the user to confirm the exact HDFC MF / AMFI / SEBI URLs** before hard-coding them; do not guess deep links.

Suggested T1 entries to confirm (placeholders):
```python
SOURCES = {
  "hdfc-mid-cap": {
    "groww": "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
    "amc_page": "<confirm: hdfcfund.com scheme page>",
    "sid_kim": "<confirm: KIM PDF URL>",
    "factsheet": "<confirm: monthly factsheet URL>",
  },
  # … other 4 schemes
  "_general": {
    "amfi_investor_education": "https://www.amfiindia.com/investor-corner",   # confirm
    "sebi_investor": "https://investor.sebi.gov.in/",                        # confirm
    "statements_cas": "<confirm: CAMS/KFintech CAS page or AMFI page>",
    "capital_gains": "<confirm: HDFC MF capital gains statement page>",
  },
}
```

## 3. Data model
```python
class FactField(BaseModel):
    value: str                 # display string, e.g. "0.77%" or "1% if redeemed within 1 year"
    value_numeric: float | None
    source_url: HttpUrl        # must be in allowlist
    source_tier: Literal["T1", "T2"]
    source_excerpt: str        # verbatim text the value came from (used by the validator)
    scraped_at: date

class SchemeFacts(BaseModel):
    scheme_id: str
    name: str                  # "HDFC Mid Cap Fund – Direct Growth"
    aliases: list[str]
    category: str
    expense_ratio: FactField | None
    exit_load: FactField | None
    min_sip: FactField | None
    min_lumpsum: FactField | None
    lock_in: FactField | None
    riskometer: FactField | None
    benchmark: FactField | None
    fund_manager: FactField | None
    launch_date: FactField | None
    aum: FactField | None
    factsheet_url: HttpUrl
```
Stored at `backend/data/facts/<scheme_id>.json`, plus `backend/data/meta.json` with `last_successful_refresh`.

Chunks in Chroma: `{id, text, scheme_id | "_general", source_url, source_tier, doc_type (scheme_page|sid|kim|factsheet|faq|education), scraped_at}`.

## 4. Ingestion pipeline (`backend/ingest/`)
1. **Fetch.** httpx with a real User-Agent, 2 retries, 15 s timeout. Groww pages are Next.js: parse the embedded `<script id="__NEXT_DATA__">` JSON first (stable and structured); fall back to visible-text parsing. PDFs (SID/KIM/factsheet) via pypdf. If a page needs JS, use Playwright as a last resort.
2. **Extract structured facts.** Deterministic parsers per field (JSON paths and regex). Only use an LLM extractor if a parser fails, and then require the returned value to appear verbatim in the page text.
3. **Chunk.** ~500 tokens, 80 overlap, split on headings. Prepend `"[HDFC Mid Cap Fund – Direct Growth] "` to each chunk so embeddings carry the scheme.
4. **Embed and upsert** into Chroma (`backend/data/chroma/`). Use a stable id = hash(url + chunk_index) so re-runs replace, not duplicate.
5. **Snapshot** raw HTML/PDF to `backend/data/raw/<date>/` for audit and diffing.
6. **Atomic swap.** Write to a temp collection and swap on success; a failed refresh never leaves a half-updated store. Update `meta.json` only on success.
7. **Schedule.** APScheduler cron 10:30 Asia/Kolkata daily. Manual trigger at `POST /api/admin/refresh` guarded by `ADMIN_TOKEN`.

## 5. Retrieval and generation
- Resolve the scheme by alias match (fuzzy, rapidfuzz ≥ 85) → metadata filter in Chroma. No scheme detected → search `_general` + all schemes, and if the answer would be scheme-specific, ask "Which scheme do you mean?" with 5 chips.
- top_k = 5, then keep chunks with similarity ≥ threshold (tune on the eval set; start at 0.35 cosine for bge-small).
- LLM prompt: system prompt from `04-GUARDRAILS.md` §5. Output JSON `{answer: str, used_chunk_ids: [..], confidence: "high"|"low"}`.
- The citation = the `source_url` of the highest-ranked **used** chunk, preferring T1. The LLM never writes URLs.

## 6. API
```
GET  /api/health                    → {status, last_refresh}
GET  /api/meta                      → {last_refresh, schemes:[{id,name,category,riskometer,source_url}], examples:[3]}
POST /api/ask   {question: str}     → AskResponse
POST /api/admin/refresh  (Bearer ADMIN_TOKEN) → {started: true}
```
```python
class AskResponse(BaseModel):
    kind: Literal["fact","process","performance_redirect","refusal","out_of_scope","pii_blocked","cannot_verify","clarify","welcome"]
    answer: str                         # ≤ 3 sentences, no URL inside
    citation: Citation | None           # {url, title, domain, tier}
    last_updated: date | None           # source scraped_at
    scheme: SchemeRef | None
    fact_type: str | None
    suggestions: list[str] = []         # follow-up chips (refusal/out-of-scope/clarify)
    footer: str | None                  # "Last updated from sources: YYYY-MM-DD", built by code
```
Rate-limit `/api/ask` (e.g. 20/min/IP via slowapi). The request body is never logged.

## 7. Folder structure
```
fundfacts/
├─ backend/
│  ├─ app/
│  │  ├─ main.py           # FastAPI app, routes, CORS, rate limit, static frontend
│  │  ├─ config.py         # pydantic-settings
│  │  ├─ schemes.py        # 5 schemes, aliases, categories
│  │  ├─ sources.py        # citation allowlist (T1/T2)
│  │  ├─ pii.py            # detectors + scrubber
│  │  ├─ intent.py         # rules + LLM classifier
│  │  ├─ facts_store.py    # load/query structured facts
│  │  ├─ retriever.py      # Chroma wrapper
│  │  ├─ llm.py            # provider-agnostic client
│  │  ├─ composer.py       # prompt + JSON parse
│  │  ├─ validator.py      # post-generation checks
│  │  ├─ formatter.py      # citation + footer
│  │  ├─ templates.py      # every fixed user-facing string
│  │  └─ pipeline.py       # orchestrates the flow above
│  ├─ ingest/
│  │  ├─ fetch.py  parse_groww.py  parse_pdf.py  extract_facts.py  chunk.py  run.py
│  ├─ data/ (gitignored except facts/ snapshot for demo)
│  └─ tests/  test_pii.py test_intent.py test_validator.py test_pipeline_eval.py
├─ frontend/
│  ├─ src/ components/ (DisclaimerBar, Header, Hero, AskCard, FactChips, ExampleCards,
│  │        AnswerPanel, RiskBadge, SourceChip, SchemeStrip, Footer) lib/api.ts lib/pii.ts
│  └─ index.html  tailwind.config.ts  src/styles/tokens.css
├─ design/tokens.css
├─ docs/  (this kit)
├─ .env.example
└─ README.md
```

## 8. Environment
```
LLM_PROVIDER=anthropic|openai|gemini|groq
LLM_MODEL=...
LLM_API_KEY=...
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5     # local via sentence-transformers; no key needed
CHROMA_DIR=backend/data/chroma
ADMIN_TOKEN=...
TZ=Asia/Kolkata
```

## 9. Deployment (simple)
A single container: FastAPI serves `/api/*` plus the built frontend from `frontend/dist`. Render / Railway / Fly with a persistent disk for `backend/data`. Run ingest once on boot if `meta.json` is missing.
