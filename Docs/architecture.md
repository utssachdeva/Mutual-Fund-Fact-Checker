# Architecture: Mutual Fund FAQ Assistant (Facts-Only RAG)

## 1. Purpose

This document defines the system architecture for a **lightweight, facts-only RAG assistant** that answers objective questions about HDFC mutual fund schemes. It is derived from [`problemStatement.md`](./problemStatement.md) and prioritizes **accuracy, citation integrity, and compliance** over conversational fluency or advisory capability.

**Selected AMC:** HDFC Mutual Fund  
**Reference product context:** Groww scheme pages (curated corpus)  
**Core principle:** Retrieve verified facts → generate short grounded answers → refuse advice

---

## 2. Design Goals

| Goal | Implication |
| --- | --- |
| Facts only | No advice, comparisons, opinions, or return calculations |
| Source-backed | Exactly one citation link per answer |
| Concise | Max 3 sentences + mandatory footer |
| Lightweight | Small curated corpus; simple RAG stack; minimal UI |
| Compliant | Privacy-safe; no PII collection; clear disclaimer |
| Transparent | Every answer includes `Last updated from sources: <date>` |

---

## 3. High-Level Architecture

> **Note:** The diagrams below use [Mermaid](https://mermaid.js.org/). Open this file in Cursor/VS Code **Markdown Preview** (or GitHub) to see the rendered line-based flowchart. A plain ` ```text ` ASCII box drawing does **not** render as a graph — it stays as monospace text.

### Online: Query Serving

```mermaid
flowchart TD
    UI["Minimal Chat UI<br/>welcome · examples · disclaimer"]
    API["App / API Layer<br/>validate · session-less"]
    PII["PII Guard"]
    CLS["Query Classifier"]
    RESOLVE["Scheme / Attribute Resolver"]
    RET["Retriever<br/>top-k + metadata"]
    GEN["Grounded Generator<br/>LLM + policy prompts"]
    FMT["Response Formatter<br/>≤3 sentences · 1 citation · last-updated"]
    VDB[("Vector Store<br/>chunks + embeddings")]
    POLICY["Prompt / Policy Layer<br/>refusal · citation rules"]

    UI -->|user query| API
    API --> PII
    PII -->|blocked| API
    PII -->|pass| CLS

    CLS -->|advisory / out-of-scope| API
    CLS -->|performance| API
    CLS -->|factual| RESOLVE

    RESOLVE --> RET
    RET <--> VDB
    RET --> GEN
    GEN --> POLICY
    POLICY --> GEN
    GEN --> FMT
    FMT -->|answer / refusal JSON| API
    API -->|render| UI
```

### Offline: Corpus Ingestion

```mermaid
flowchart LR
    CRON["GitHub Actions Scheduler<br/>Daily 10:30 AM IST (0 5 * * * UTC)"]
    BTN["UI Refresh Data Button<br/>workflow_dispatch / local fallback"]
    SRC["Groww scheme URLs<br/>5 HDFC Direct Growth pages"]
    FETCH["Fetch / Snapshot"]
    EXT["Extract fields<br/>expense · exit load · SIP · …"]
    CHUNK["Field-aware Chunking"]
    EMB["Embed"]
    VDB[("Vector Store")]
    MAN["Corpus Manifest<br/>last_updated · source_url"]

    CRON --> FETCH
    BTN --> FETCH
    SRC --> FETCH --> EXT --> CHUNK --> EMB --> VDB
    CHUNK --> MAN
    MAN -.-> VDB
```

### Runtime vs Offline

| Mode | Responsibility |
| --- | --- |
| **Offline (ingest & scheduler)** | Triggered daily at 10:30 AM IST via GitHub Actions (`cron: 0 5 * * *` UTC) or on demand via the UI **Refresh Data** button (`workflow_dispatch` / local fallback); scrapes curated URLs, normalizes fields, chunks, embeds, writes vector index + source metadata |
| **Online (query)** | Classify intent, retrieve, generate grounded answer or refuse, format response |

---

## 4. System Components

### 4.1 User Interface (Minimal)

**Responsibilities**

- Show welcome message and product framing
- Display three example factual questions
- Keep disclaimer always visible: `Facts-only. No investment advice.`
- Accept a free-text query and render the assistant response
- Show citation link and last-updated footer clearly
- Provide a **Refresh Data** button to initiate the data-update scheduler on demand (`workflow_dispatch` via GitHub Actions API, with local ingest fallback) and display clear status feedback

**Suggested example questions**

1. What is the expense ratio of HDFC Large Cap Fund – Direct Growth?
2. What is the exit load for HDFC Mid Cap Fund – Direct Growth?
3. What is the minimum SIP amount for HDFC Small Cap Fund – Direct Growth?

**Non-goals for UI**

- User accounts, chat history persistence, analytics on personal data
- Portfolio tools, calculators, comparison widgets

---

### 4.2 Application / API Layer

**Responsibilities**

- Expose a single primary endpoint, e.g. `POST /ask`
- Validate input length and content
- Block obvious PII patterns (PAN, Aadhaar, account numbers, OTP, email, phone)
- Return structured JSON for the UI to render
- Remain session-less (no user identity storage)

**Suggested response schema**

```json
{
  "type": "answer | refusal | factsheet_redirect",
  "text": "string (max 3 sentences for answers)",
  "citation_url": "https://...",
  "last_updated": "YYYY-MM-DD",
  "disclaimer": "Facts-only. No investment advice."
}
```

---

### 4.3 Query Orchestrator

The orchestrator is the online control plane. It runs a fixed pipeline:

1. **Normalize query** (trim, basic cleanup)
2. **PII gate** → hard refuse if sensitive identifiers detected
3. **Intent classification**
4. **Branch:**
   - `advisory` → refusal template + educational link
   - `performance` → factsheet-only redirect (no calculations/comparisons)
   - `out_of_scope` → polite refusal
   - `factual` → retrieve → generate → format
5. **Post-validate** answer constraints before returning

---

### 4.4 Intent Classifier

Lightweight classification (rules + optional small LLM call) into:

| Intent | Examples | Action |
| --- | --- | --- |
| `factual` | expense ratio, exit load, min SIP, riskometer, benchmark, lock-in, statement download steps | RAG answer |
| `advisory` | “Should I invest?”, “Which fund is better?” | Refuse + AMFI/SEBI link |
| `performance` | returns, CAGR, “how has it done”, comparisons | Link to official factsheet only |
| `out_of_scope` | unrelated topics, other AMCs not in corpus | Refuse politely |
| `pii_sensitive` | PAN/Aadhaar/account/OTP/contact details | Hard refuse; do not store |

**Advisory refusal policy**

- Polite and clear
- Restate facts-only limitation
- Include one educational link (AMFI investor education or SEBI investor resources)

---

### 4.5 Retriever

**Input:** classified factual query  
**Output:** top-k chunks with metadata (`scheme_name`, `field`, `source_url`, `last_updated`)

**Retrieval strategy (recommended)**

1. Embed the user query
2. Similarity search over the vector index (top-k = 3–5)
3. Optional metadata filters (scheme name / attribute type) when detectable
4. Rank by semantic score; prefer chunks with explicit field labels (e.g., `expense_ratio`)
5. Pass only high-confidence chunks to the generator; if confidence is low, refuse or ask for clarification within facts-only bounds

**Why metadata matters**

Scheme pages share similar language. Filtering by `scheme_id` and `attribute` reduces cross-scheme leakage (e.g., quoting Small Cap exit load for Large Cap).

---

### 4.6 Grounded Generator

**Model role:** compose a short answer **only** from retrieved context.

**Hard constraints in system prompt**

- Use retrieved facts only; never invent numbers or policies
- Max 3 sentences
- Exactly one citation URL (from retrieved metadata)
- No advice, rankings, predictions, or comparisons
- Append footer: `Last updated from sources: <date>`
- If context is insufficient → say so and refuse to guess

**Generation pattern**

```text
System: facts-only mutual fund assistant policies...
Context: [chunk1] [chunk2] ...
User: <query>
Assistant: <=3 sentences + citation + last-updated footer>
```

---

### 4.7 Response Formatter / Validator

Post-generation checks before UI delivery:

| Check | Rule |
| --- | --- |
| Length | ≤ 3 sentences |
| Citation | Exactly one URL present |
| Footer | `Last updated from sources: YYYY-MM-DD` present |
| Advice language | Block phrases like “you should”, “better fund”, “recommend” |
| Grounding | Key numeric/policy claims appear in retrieved context |

If validation fails → regenerate once with stricter prompt, else return safe refusal.

---

### 4.8 Ingestion Pipeline (Offline)

Builds the curated corpus from the approved Groww scheme URLs.

#### Source URLs (corpus seed)

| Scheme | URL |
| --- | --- |
| HDFC Mid Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |
| HDFC Small Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| HDFC Large Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| HDFC Silver ETF FoF – Direct Growth | https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth |
| HDFC Multi Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth |

#### Pipeline stages

```text
Fetch HTML
  → Extract structured fields + narrative sections
  → Normalize units/labels
  → Chunk (field-aware preferred)
  → Attach metadata (scheme, field, source_url, scraped_at)
  → Embed
  → Upsert into vector store
  → Persist corpus manifest / last_updated
```

#### Target factual fields to extract

- Expense ratio
- Exit load
- Minimum SIP / minimum investment
- Lock-in (where applicable, e.g., ELSS; otherwise state none/NA if present in source)
- Riskometer / risk classification
- Benchmark index
- Category / sub-category
- Statement / capital gains report download process (if present on page or linked official help docs in scope)
- Factsheet link (for performance redirects)

#### Chunking strategy

Prefer **field-aware chunks** over naive fixed windows:

- One chunk per attribute when possible (`expense_ratio`, `exit_load`, …)
- Keep short supporting context in the same chunk
- Avoid mixing multiple schemes in one chunk
- Store canonical `source_url` on every chunk

This improves citation precision and reduces hallucinated cross-field answers.

---

### 4.9 Vector Store & Embeddings

**Responsibilities**

- Persist chunk embeddings and metadata
- Support top-k similarity search and metadata filters
- Remain local/lightweight for a bootcamp-scale corpus (5 schemes)

**Metadata schema (per chunk)**

```json
{
  "chunk_id": "hdfc_large_cap_expense_ratio",
  "scheme_id": "hdfc-large-cap-fund-direct-growth",
  "scheme_name": "HDFC Large Cap Fund - Direct Growth",
  "amc": "HDFC",
  "attribute": "expense_ratio",
  "text": "...",
  "source_url": "https://groww.in/mutual-funds/...",
  "factsheet_url": "https://...",
  "last_updated": "2026-03-01",
  "scraped_at": "2026-03-02T10:00:00Z"
}
```

---

## 5. End-to-End Data Flows

### 5.1 Factual query (happy path)

```text
User: "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
  → PII gate: pass
  → Intent: factual
  → Retrieve: expense_ratio chunk for that scheme
  → Generate: 1–2 sentence fact from context
  → Validate: length, citation, footer
  → UI: answer + source link + last updated
```

### 5.2 Advisory query (refusal path)

```text
User: "Should I invest in HDFC Mid Cap?"
  → Intent: advisory
  → Skip retrieval/generation for advice
  → Return polite refusal + facts-only reminder + AMFI/SEBI educational link
```

### 5.3 Performance query (factsheet redirect)

```text
User: "What are the 3-year returns?"
  → Intent: performance
  → Do not compute/compare returns
  → Return official factsheet link only (plus disclaimer)
```

### 5.4 PII query (hard block)

```text
User includes PAN / account number / OTP / phone / email
  → Block immediately
  → Do not log raw PII
  → Instruct user not to share sensitive details
```

---

## 6. Recommended Tech Stack (Lightweight)

This stack is a practical default for a bootcamp RAG build; swap components if needed without changing architecture boundaries.

| Layer | Option | Notes |
| --- | --- | --- |
| UI | Streamlit or Gradio | Fast minimal chat surface |
| API / orchestration | Python (FastAPI optional) | Can be embedded in Streamlit for simplicity |
| Scraping / parsing | `httpx`/`requests` + BeautifulSoup / readability | Respect site terms; store snapshots |
| Chunking | Custom field extractors + LangChain/LlamaIndex helpers | Field-aware preferred |
| Embeddings | OpenAI / Gemini / local sentence-transformers | Keep dims consistent at index time |
| Vector DB | Chroma / FAISS | Sufficient for small corpus |
| LLM | Any instruction-tuned model with strong grounding | Temperature low (e.g., 0–0.2) |
| Config | `.env` + YAML corpus manifest | No secrets in repo |
| Logging | Structured app logs without PII | Query text optional and redacted |

---

## 7. Proposed Repository Structure

```text
Mutual Fund/
├── Docs/
│   ├── problemStatement.md
│   ├── problemStatement.txt
│   └── architecture.md
├── data/
│   ├── raw/                 # saved HTML/snapshots
│   ├── processed/           # cleaned JSON field extracts
│   └── manifest.json        # schemes, urls, last_updated
├── src/
│   ├── ingest/
│   │   ├── fetch.py
│   │   ├── extract.py
│   │   ├── chunk.py
│   │   └── index.py
│   ├── rag/
│   │   ├── classifier.py
│   │   ├── retriever.py
│   │   ├── generator.py
│   │   ├── formatter.py
│   │   └── pipeline.py
│   ├── guardrails/
│   │   ├── pii.py
│   │   ├── advice.py
│   │   └── prompts.py
│   ├── ui/
│   │   └── app.py
│   └── config.py
├── tests/
│   ├── test_classifier.py
│   ├── test_retriever.py
│   ├── test_formatter.py
│   └── fixtures/
├── .env.example
├── requirements.txt
└── README.md
```

---

## 8. Prompt & Policy Architecture

### 8.1 System policy (always on)

- You are a facts-only mutual fund FAQ assistant for selected HDFC schemes.
- Answer only from provided context.
- Never give investment advice or recommendations.
- Never compare funds or compute returns.
- Keep answers to at most 3 sentences.
- Include exactly one source URL from context.
- End with `Last updated from sources: <date>`.
- If unsure or context missing, refuse to speculate.

### 8.2 Refusal templates

**Advisory**

> I can only share verified facts from official sources and cannot advise whether you should invest or which fund is better. For investor education, see: \<AMFI/SEBI link\>.  
> Facts-only. No investment advice.

**Insufficient context**

> I don’t have a verified source for that in the current corpus, so I can’t answer factually. Please ask about expense ratio, exit load, SIP minimum, riskometer, benchmark, or related scheme facts.

**Performance**

> I can’t calculate or compare returns. Please refer to the official factsheet: \<factsheet_url\>.  
> Last updated from sources: \<date\>

---

## 9. Compliance, Privacy, and Safety Controls

| Control | Implementation |
| --- | --- |
| No investment advice | Intent classifier + prompt bans + output phrase filter |
| Official sources only | Corpus allowlist; no blog/aggregator ingestion |
| Single citation | Formatter enforces exactly one URL |
| Last-updated footer | Derived from chunk metadata / manifest |
| No PII processing | Regex/heuristic gate; no persistence of sensitive fields |
| No accounts / OTP handling | Explicitly out of scope; refuse and warn |
| Disclaimer | Always visible in UI and included in API payload |

**Explicitly never store**

- PAN, Aadhaar, account numbers, OTPs, emails, phone numbers

---

## 10. Freshness & Source Integrity

Because mutual fund attributes change (expense ratio, exit load, etc.):

1. Store `scraped_at` and `last_updated` per chunk/scheme
2. Run ingestion automatically every day at **10:30 AM IST** (`cron: '0 5 * * *'` UTC) via GitHub Actions (`.github/workflows/refresh-data.yml`), committing updated artifacts only when changes occur
3. Allow users to initiate an on-demand refresh from the UI **Refresh Data** button via GitHub Actions `workflow_dispatch` (or local fallback when GitHub dispatch env vars are not configured), with concurrency protection to prevent overlapping runs
4. Surface the date in every answer footer
5. Keep raw snapshots under `data/raw/` for auditability
6. If source extraction fails for a field, mark it unavailable rather than guessing

---

## 11. Evaluation Plan (Success Criteria Mapping)

| Success criterion | How to verify |
| --- | --- |
| Accurate factual retrieval | Golden set of Q&A against known extracted fields |
| Facts-only adherence | Advisory/performance test suite must all refuse correctly |
| Valid citations | Every answer contains exactly one allowlisted URL |
| Refusal quality | Manual rubric: polite, clear, educational link present |
| UX clarity | UI checklist: welcome, 3 examples, persistent disclaimer |

**Suggested automated tests**

- Classifier labels for factual vs advisory fixtures
- Retriever returns correct scheme/attribute for seeded queries
- Formatter rejects answers missing citation/footer or exceeding 3 sentences
- PII gate blocks sample PAN/Aadhaar/phone strings

---

## 12. Deployment Topology (Simple)

```text
Developer machine / single host
├── Streamlit/Gradio UI (includes Refresh Data trigger)
├── RAG pipeline process
├── Local vector index (Chroma/FAISS)
└── LLM via API key (or local model)

GitHub Actions (scheduled & on-demand runner)
└── .github/workflows/refresh-data.yml (daily 10:30 AM IST + workflow_dispatch)
```

No user database. No auth system. No long-term chat store. Configuration via environment variables.

---

## 13. Risks & Mitigations

| Risk | Mitigation |
| --- | --- |
| Cross-scheme fact leakage | Metadata filters + scheme-scoped retrieval |
| Stale attributes | Re-ingest + visible last-updated date |
| LLM hallucination | Strict grounding prompt + validation against context |
| Advice slipping through | Multi-layer refusal (intent + prompt + output filter) |
| Source page structure changes | Snapshot tests; resilient field extractors; manifest health checks |
| Scope creep into portfolio advice | Hard product boundary in prompts and UI copy |

---

## 14. Known Architectural Limitations

- Corpus is limited to **five HDFC Direct Growth schemes** from the approved URL list
- Groww pages are used as the curated project corpus; deeper AMC/AMFI/SEBI documents can be added later within the official-sources policy
- No live portfolio, KYC, transaction, or account workflows
- No performance analytics or fund ranking features
- Retrieval quality depends on extraction quality of structured fields
- Single-turn FAQ focus (multi-turn memory intentionally minimal/absent for privacy and simplicity)

---

## 15. Implementation Phases

### Phase 1 — Corpus & Ingest

- Fetch and snapshot the five scheme pages
- Extract target fields into normalized JSON
- Build field-aware chunks + manifest with `last_updated`

### Phase 2 — Index & Retrieve

- Embed chunks and load vector store
- Implement scheme/attribute-aware retrieval
- Add retrieval unit tests with golden queries

### Phase 3 — Guardrails & Generation

- Implement intent classifier and PII gate
- Wire grounded generator + response validator
- Add refusal/factsheet templates

### Phase 4 — UI & README

- Minimal chat UI with welcome, examples, disclaimer
- End-to-end demo flows (fact, refuse, factsheet redirect)
- Document setup, architecture summary, limitations, disclaimer

### Phase 5 — Evaluation Hardening

- Golden factual suite
- Advisory/performance refusal suite
- Citation and formatting compliance checks

### Phase 6 — Automated & On-Demand Data Refresh (Scheduler)

- GitHub Actions workflow running daily at 10:30 AM IST (`0 5 * * *` UTC) with `workflow_dispatch`
- Scheduler trigger module (`src/ingest/scheduler.py`) for GitHub Actions API dispatch + local fallback
- UI **Refresh Data** button with status feedback and unit tests

---

## 16. Architecture Decision Summary

| Decision | Choice | Why |
| --- | --- | --- |
| Pattern | Lightweight RAG | Ground answers in curated official pages |
| Corpus | 5 HDFC schemes (Groww URLs) | Matches problem scope |
| Chunking | Field-aware | Better precision and citations |
| Query control | Intent-first orchestration | Enforce facts-only before generation |
| Performance asks | Factsheet link only | Avoid calculations/comparisons |
| UI | Minimal single-page chat | Meets deliverable without product sprawl |
| Privacy | Session-less + PII block | Compliance with stated constraints |

---

## 17. Traceability to Problem Statement

| Requirement | Architecture coverage |
| --- | --- |
| Facts-only FAQ assistant | Intent gate + grounded generator + output filters |
| RAG over curated corpus | Ingestion + vector retrieval + context-bound LLM |
| Max 3 sentences | Formatter/validator |
| Exactly one citation | Metadata `source_url` + formatter rule |
| Last-updated footer | Chunk/manifest dates surfaced in every answer |
| Refuse advisory queries | Classifier + refusal templates + educational links |
| Minimal UI with disclaimer | UI component contract |
| Automated daily refresh (10:30 AM IST) & UI trigger | GitHub Actions `cron` + `workflow_dispatch` + UI Refresh Data button |
| No PII collection | API PII gate; no user data store |
| README deliverable | To be produced from this architecture + setup notes |

---

## 18. One-Line Architecture Thesis

**Classify first, retrieve narrowly, generate only from allowlisted context, and refuse everything that is advice, comparison, performance math, or privacy-sensitive.**
