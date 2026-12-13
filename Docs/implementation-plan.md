# Implementation Plan: Mutual Fund FAQ Assistant

Phase-wise build plan derived from [`architecture.md`](./architecture.md) and [`problemStatement.md`](./problemStatement.md).

**Goal:** Ship a lightweight, facts-only RAG assistant for five HDFC Direct Growth schemes with citations, refusal handling, and a minimal UI.

**LLM decision:** Use **Groq** with **`openai/gpt-oss-120b`** for intent classification, scheme/attribute resolution, and grounded generation. Keep embeddings on a separate local model (`BAAI/bge-small-en-v1.5`). A stronger chat model improves parsing of messy questions. It does not replace retrieval, and it must not answer from its own knowledge.

**Default stack:** Python · Streamlit · Chroma · BeautifulSoup · Groq (`openai/gpt-oss-120b`) · `BAAI/bge-small-en-v1.5` (local embeddings)

**Groq free-tier limits (plan against these):** 30 requests/min · 1K requests/day · 8K tokens/min · 200K tokens/day. Prefer the advisory rule pre-check and refusal templates so PII / advice / comparison / performance paths skip the generator. Keep classifier + generator prompts short.

**Control principle:** The LLM writes candidate text. Deterministic code owns PII blocking, the citation URL, the last-updated date, the sentence cap, and the final refuse-or-accept decision.

---

## What changed after the architecture recheck

| Architecture requirement | Previous plan gap | Updated approach |
| --- | --- | --- |
| §4.4 Classifier may use an LLM | Rules first, “LLM later” | Stronger LLM is primary for intent, behind a strict JSON schema. Rules stay only as a cheap pre-check |
| Online diagram has a **Scheme Resolver** between classifier and retriever | Resolver buried inside the retriever | First-class `src/rag/resolver.py` |
| §4.5 Pass only high-confidence chunks | No confidence gate | Refuse with the insufficient-context template when the top score is below threshold |
| §4.7 Ground claims in retrieved text | Advice-phrase filter only | Reject numbers and policy claims that do not appear in the retrieved chunks |
| Exactly one citation + footer from sources | LLM was allowed to emit both | Formatter **overwrites** citation and footer from chunk metadata |
| §6 / §9 Logs must not contain PII | Logging not planned | Redacting logger; never persist raw blocked queries |
| §10 Freshness | Date mentioned, not enforced | `last_updated` comes only from the manifest/chunk; missing fields stay unavailable |
| §6 “YAML manifest” vs §7 `manifest.json` | Unspecified | Use `data/manifest.json` as in the repository layout |
| One citation per answer | Multi-scheme questions unspecified | Comparison and multi-scheme questions are refusals, because one answer cannot cite two schemes |

Architecture boundaries stay the same. Only the model role inside those boundaries changes.

---

## Plan Overview

```mermaid
flowchart LR
    P0["Phase 0<br/>Project Setup"]
    P1["Phase 1<br/>Corpus and Ingest"]
    P2["Phase 2<br/>Index and Retrieve"]
    P3["Phase 3<br/>Guardrails and Generation"]
    P4["Phase 4<br/>UI and README"]
    P5["Phase 5<br/>Evaluation Hardening"]
    P6["Phase 6<br/>Scheduled & On-Demand Refresh"]

    P0 --> P1 --> P2 --> P3 --> P4 --> P5 --> P6
```

| Phase | Focus | Primary outcome |
| --- | --- | --- |
| 0 | Repo, env, model config | Runnable skeleton with chat and embedding models separated |
| 1 | Fetch, extract, chunk | Normalized corpus + manifest |
| 2 | Embed, index, resolve, retrieve | Scheme-scoped retrieval with a confidence gate |
| 3 | Classify, refuse, generate, format | Full online pipeline; LLM text inside a deterministic envelope |
| 4 | Minimal UI + docs | Demo-ready product surface |
| 5 | Tests and compliance | Success criteria hold, including subtle advice |
| 6 | GitHub Actions scheduler + UI trigger | Daily 10:30 AM IST refresh + user-initiated refresh button |

**Dependency rule:** Do not start a phase until the previous phase’s exit criteria pass.

---

## LLM usage map

Two models, two jobs. Do not embed with the chat model, and do not generate answers with the embedding model.

| Step | Component | Uses the chat LLM? | Why |
| --- | --- | --- | --- |
| Ingest extract | `extract.py` | No | Fields must be parsed from HTML, not guessed |
| Embed / index | `index.py` | No — embedding model only | Vector space must stay stable |
| PII gate | `pii.py` | No | Never send PAN, Aadhaar, account numbers, OTPs, emails, or phones to a model |
| Intent | `classifier.py` | Yes — Groq structured JSON | `openai/gpt-oss-120b` handles paraphrases (“is the fee high”, “lock in for tax saver”) |
| Scheme + attribute | `resolver.py` | From classifier JSON (+ keyword alias backfill) | Map free text onto the five `scheme_id`s and known attributes; no extra LLM call |
| Retrieve | `retriever.py` | No | Vector search + metadata filter |
| Answer sentences | `generator.py` | Yes — Groq, context only, temperature 0–0.2 | Compose ≤3 factual sentences |
| Citation, date, accept/reject | `formatter.py` | No | Stops a fluent model from inventing a link or a date |
| Advisory / performance / low confidence | templates | No | Fixed copy + fixed AMFI/SEBI or factsheet link |

**Call budget per factual question:** one structured Groq call (intent + scheme + attribute) and one generation call (≤2 with the formatter’s single regenerate). Refusals, PII blocks, and performance redirects do not call the generator. Stay within Groq limits: **30 RPM / 1K RPD / 8K TPM / 200K TPD**.

**Structured output for the first call:**

```json
{
  "intent": "factual | advisory | performance | out_of_scope",
  "scheme_id": "hdfc-large-cap-fund-direct-growth | null",
  "attribute": "expense_ratio | exit_load | min_sip | lock_in | riskometer | benchmark | category | statements | null",
  "reason": "short"
}
```

The enum is closed. If the model returns a scheme or attribute outside the corpus, treat it as `out_of_scope` or insufficient context. Do not let it invent a sixth fund.

**Config (`.env`, no secrets in git):**

```text
LLM_PROVIDER=groq
LLM_MODEL=openai/gpt-oss-120b
LLM_TEMPERATURE=0.1
GROQ_API_KEY=              # never commit; OpenAI-compatible client → api.groq.com
# LLM_BASE_URL=https://api.groq.com/openai/v1   # optional override
LLM_MAX_TOKENS_CLASSIFY=96 # completion cap for structured intent JSON
LLM_MAX_TOKENS_GENERATE=120
LLM_CONTEXT_CHARS=700      # max retrieved text chars sent to the generator
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5   # not bge-large; see Phase 2
TOP_K=4
MIN_RETRIEVAL_SCORE=0.55   # live-index band: nonsense~0.48–0.52, good hits≥~0.83
```

---

## Phase 0 — Project Setup

**Objective:** Create a configurable skeleton that matches architecture §7 and pins the two models.

### Tasks

1. Initialize the repository structure:
   - `src/ingest/`, `src/rag/`, `src/guardrails/`, `src/ui/`
   - `data/raw/`, `data/processed/`, `data/index/`, `tests/fixtures/`
   - Package `__init__.py` files so `src` imports cleanly
2. Add `requirements.txt`: HTTP client, BeautifulSoup, vector store, Streamlit, the selected LLM SDK, the embedding SDK, pytest.
3. Add `.env.example` with the keys in the LLM usage map (`LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-120b`, `GROQ_API_KEY`), plus `MAX_QUERY_CHARS`. Never commit a real `.env`.
4. Implement `src/config.py` to load env, paths, the scheme allowlist, and the fixed educational URLs:
   - AMFI investor-education link
   - SEBI investor-education link
5. Create `data/manifest.json` listing the five scheme URLs, empty field coverage, and null `last_updated`.
6. Add a redacting logger stub (`src/guardrails` or `src/logging.py`) that strips PII-shaped tokens before any log line is written.
7. Leave `README.md` as a short pointer. Phase 4 fills it in.

### Target files

```text
requirements.txt
.env.example
src/__init__.py
src/config.py
data/manifest.json
README.md
```

### Exit criteria

- [ ] `python -c "from src import config"` succeeds
- [ ] Manifest lists all 5 Groww scheme URLs
- [ ] `.env.example` separates `LLM_MODEL` and `EMBEDDING_MODEL`
- [ ] Folder layout matches architecture §7
- [ ] No API key is present in the repo

---

## Phase 1 — Corpus and Ingest

**Objective:** Snapshot the five scheme pages and produce field-aware chunks. Extraction stays deterministic. The chat model is not used here.

### Tasks

1. **Fetch / snapshot** (`src/ingest/fetch.py`)
   - Download the five scheme pages.
   - Save raw HTML under `data/raw/<scheme_id>/`.
   - Record `scraped_at`.
2. **Extract** (`src/ingest/extract.py`)
   - Pull these fields into `data/processed/<scheme_id>.json`:
     - expense ratio, exit load, minimum SIP, minimum investment
     - lock-in when the page states it, otherwise an explicit `unavailable` (do not assume ELSS rules for these five schemes)
     - riskometer, benchmark, category
     - factsheet URL
     - statement / capital-gains download steps, when the page contains them
   - If a label is missing, store `unavailable`. Never fill from model memory.
   - Also persist a curated narrative backup (architecture “structured fields + narrative sections”):
     - `sections`: investment objective, category description, tax implication, stamp duty, fund managers, exit-load detail, minimum-investments detail
     - `page_context`: safe non-performance scalars (plan type, launch date, ISIN, …)
     - `raw_html_path`: pointer back to `data/raw/<scheme_id>/page.html`
   - Do **not** copy returns calculators, rankings, peer compares, or NAV/performance FAQ answers into processed (facts-only + no calculated performance).
3. **Chunk** (`src/ingest/chunk.py`)
   - Build indexable chunks from `data/processed/<scheme_id>.json` only. No HTML re-parse and no LLM.
   - Write `data/processed/<scheme_id>.chunks.json` (array of chunk objects) plus a combined `data/processed/chunks.jsonl` for indexing.
   - Follow the **processed-corpus chunking strategy** below (derived from the current `data/processed/` snapshot).
4. **Manifest**
   - Update `data/manifest.json` with field coverage, factsheet URL, source URL, and `last_updated` per scheme.
5. **Entrypoint**
   - `python -m src.ingest` runs fetch → extract → chunk and prints a coverage table (which fields are present vs unavailable).

### Processed-corpus findings (research input for chunking)

Snapshot researched: five `data/processed/*.json` records **after narrative-backup extract** (fields + `sections` + `page_context` + `raw_html_path`), plus the current `chunks.jsonl` (64 lines before this strategy refresh).

#### Primary `fields`

| Observation | Evidence | Chunking implication |
| --- | --- | --- |
| Stable present set | `expense_ratio`, `exit_load`, `min_sip`, `min_investment`, `riskometer`, `benchmark`, `category` present on all 5 | Index six primary attributes; fold `min_investment` into `min_sip` text |
| Always-missing set | `lock_in`, `factsheet_url`, `statements` = `unavailable` on all 5 | Do not embed unavailable stubs; refuse / factsheet path uses manifest |
| Cross-scheme collisions | `min_sip`/`min_investment` = `₹100` ×5; `riskometer` = `Very High Risk` ×5; equity `exit_load` near-duplicate | Every chunk `text` must lead with `scheme_name`; retrieve with `scheme_id` filter |
| Discriminative fields | `expense_ratio`, `benchmark`, `category`, objectives unique per scheme | One-attribute primary chunks still preferred |
| Freshness | `page_last_updated=2026-12-03` (`nav_date`) on all; `scraped_at` ~2026-12-04 | Chunk `last_updated` = page date when present, else scrape date |
| Primary text size | Current primary chunk texts ~64–102 chars | Keep short labeled templates (&lt; 300 chars) |

#### Narrative `sections` (backup quality audit)

| Section | Present | Research note | Index as secondary? |
| --- | --- | --- | --- |
| `investment_objective` | 5/5 | Unique per scheme; high-signal factual prose | **Yes** |
| `tax_implication` | 5/5 | Equity tax text shared 4/5; Silver distinct (slab / 2Y rule) | **Yes** (scheme filter mandatory) |
| `fund_managers` | 5/5 | Unique; longest backup (~434–855 chars) | **Yes** |
| `stamp_duty` | 5/5 | Identical `0.005%` text on all 5 | **Yes** (scheme-scoped; useful for stamp-duty asks) |
| `exit_load_detail` | 5/5 | Exact duplicate of primary `exit_load` on every scheme | **No** — keep in processed JSON only |
| `minimum_investments_detail` | 5/5 | Identical across all 5; already covered by primary `min_sip` | **No** — keep in processed JSON only |
| `category_description` | 4/5 | **Unreliable:** all four equity schemes share the same “Contra funds…” Groww `category_info` blurb, which contradicts primary `category` (Large/Mid/Small/Multi Cap). Silver has none | **No** — do not embed until extract is fixed; keep raw string for audit only |

#### `page_context`

- Safe scalars present: `fund_name`, `plan_type`, `scheme_type`, `fund_house`, `launch_date`, `fund_manager`, `isin`, `groww_scheme_code`, `stamp_duty`.
- Useful for debugging and future typed facts; **do not** dump as free-text chunks in Phase 1 (not in the classifier attribute enum; would collide on `Direct` / `Growth` / fund house).
- Full HTML remains at `raw_html_path` for re-extract.

**Expected index size after this refresh:** **30 primary** + **20 secondary** = **50 chunks**  
(secondary = `investment_objective` + `tax_implication` + `fund_managers` + `stamp_duty` × 5).  
Previous “index every non-empty section” build produced 64 chunks and over-weighted duplicates / bad category copy.

### Chunking strategy (Task 3 detail)

**Tier A — primary (answerable classifier attributes)**

`expense_ratio` · `exit_load` · `min_sip` · `riskometer` · `benchmark` · `category`

- `retrieval_role: "primary"`
- `attribute` = field name; `section: null`
- Source: `fields.*` only

**Tier B — secondary narrative (backup / non-enum factual prose)**

Index only these allowlisted `sections` keys when non-empty:

`investment_objective` · `tax_implication` · `fund_managers` · `stamp_duty`

- `retrieval_role: "secondary"`
- `attribute: "narrative"`
- `section: <section_key>`
- Text: `{scheme_name} [<section label>]: {section body}`
- Still scheme-scoped and cited via `source_url`

**Store in processed JSON but do not embed**

- `sections.exit_load_detail`, `sections.minimum_investments_detail` (duplicate primary)
- `sections.category_description` (known bad/cross-scheme copy on this corpus)
- Entire `page_context` object (metadata only for now)
- `lock_in` / `statements` while `unavailable`
- `factsheet_url` as an attribute chunk (metadata + manifest only)
- `min_investment` as its own indexed attribute
- Returns, rankings, peer tables, performance FAQ prose

**Hard rules**

1. One chunk = one `scheme_id` + one primary `attribute`, **or** one `scheme_id` + `attribute=narrative` + one `section`. Never mix schemes.
2. Skip `fields` values that are exactly `unavailable`. Skip non-allowlisted / empty sections for embedding.
3. `source_url` is always the Groww page from the processed record / allowlist.
4. Metadata must match architecture §4.9, plus chunking helpers: `retrieval_role`, `section` (nullable), optional `value`.
5. Embeddings use `text` only. Prefer primary hits over secondary at retrieve time.

**`chunk_id`**

- Primary: `{scheme_id}_{attribute}`
- Secondary: `{scheme_id}_narrative_{section}`

**Primary `text` templates (deterministic):**

| attribute | Template |
| --- | --- |
| `expense_ratio` | `{scheme_name}: expense ratio (TER) is {value}.` |
| `exit_load` | `{scheme_name}: exit load — {value}.` (if value already starts with “exit load”, omit the repeated label) |
| `min_sip` | If equal to `min_investment`: `{scheme_name}: minimum SIP is {min_sip}; minimum investment / lumpsum is {min_investment}.` Else include both amounts when investment differs; SIP-only if investment unavailable |
| `riskometer` | `{scheme_name}: riskometer / risk level is {value}.` |
| `benchmark` | `{scheme_name}: fund benchmark is {value}.` |
| `category` | `{scheme_name}: category is {value}.` |

**Example primary chunk:**

```json
{
  "chunk_id": "hdfc-large-cap-fund-direct-growth_expense_ratio",
  "scheme_id": "hdfc-large-cap-fund-direct-growth",
  "scheme_name": "HDFC Large Cap Fund - Direct Growth",
  "amc": "HDFC",
  "attribute": "expense_ratio",
  "section": null,
  "retrieval_role": "primary",
  "value": "0.98%",
  "text": "HDFC Large Cap Fund - Direct Growth: expense ratio (TER) is 0.98%.",
  "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
  "factsheet_url": null,
  "last_updated": "2026-12-03",
  "scraped_at": "2026-12-04T11:17:52Z"
}
```

**Example secondary chunk:**

```json
{
  "chunk_id": "hdfc-large-cap-fund-direct-growth_narrative_investment_objective",
  "scheme_id": "hdfc-large-cap-fund-direct-growth",
  "scheme_name": "HDFC Large Cap Fund - Direct Growth",
  "amc": "HDFC",
  "attribute": "narrative",
  "section": "investment_objective",
  "retrieval_role": "secondary",
  "value": "The scheme seeks to provide long-term capital appreciation/income by investing predominantly in Large-Cap companies.",
  "text": "HDFC Large Cap Fund - Direct Growth [investment objective]: The scheme seeks to provide long-term capital appreciation/income by investing predominantly in Large-Cap companies.",
  "source_url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
  "factsheet_url": null,
  "last_updated": "2026-12-03",
  "scraped_at": "2026-12-04T11:17:52Z"
}
```

**Retrieve-time contract (Phase 2/3; enforced by this chunk design):**

1. Always filter by `scheme_id` when resolved; colliding SIP/risk/stamp/tax texts must not cross schemes.
2. If a primary `attribute` is resolved and present → retrieve **only** matching primary chunks (`retrieval_role=primary`). Do not blend in narrative duplicates.
3. If that attribute is `unavailable` / missing → return no primary context; optionally search allowlisted secondary sections only when the question clearly needs objective / tax / manager / stamp-duty prose (not as a way to invent expense ratio or exit load).
4. Never answer category from `category_description` on this corpus; trust primary `category` only.
5. Never use secondary chunks to satisfy performance questions (factsheet / refuse path stays separate).

### Corpus seed

| Scheme | URL |
| --- | --- |
| HDFC Mid Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |
| HDFC Small Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| HDFC Large Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| HDFC Silver ETF FoF – Direct Growth | https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth |
| HDFC Multi Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth |

### Exit criteria

- [x] All 5 pages are snapshotted under `data/raw/`
- [x] Each scheme has processed JSON; missing fields are `unavailable`, not invented
- [x] Processed JSON includes `sections`, `page_context`, and `raw_html_path`
- [x] Chunks are one scheme + one primary attribute or one narrative section; all carry `source_url`
- [x] Index yields **30 primary + 20 secondary = 50** chunks for the current corpus
- [x] Secondary index allowlist is only objective / tax / managers / stamp duty
- [x] `exit_load_detail`, `minimum_investments_detail`, and `category_description` are not embedded
- [x] Every chunk `text` includes `scheme_name`
- [x] Manifest coverage table is complete
- [x] Ingest does not call the chat LLM

### Risks

| Risk | Mitigation |
| --- | --- |
| Page HTML structure changes | Label-based extractors plus raw snapshots |
| A fact is missing on the page | Store `unavailable` and let the online path refuse; do not embed unavailable stubs |
| `last_updated` is not on the page | Fall back to the scrape date and record that fallback in the manifest |
| Cross-scheme identical facts (SIP, riskometer, stamp duty, equity tax) | Scheme name in chunk text + mandatory `scheme_id` metadata filter |
| Duplicate primary/secondary content | Do not embed `exit_load_detail` / `minimum_investments_detail`; prefer primary at retrieve time |
| Bad Groww `category_info` copy (“Contra…”) on equity schemes | Keep in processed for audit; **exclude** from secondary index; answer category only from primary `fields.category` |
| No factsheet URL on Groww snapshot | Keep `factsheet_url` null in metadata/manifest; do not invent a link |
| Long `fund_managers` chunks (~400–900 chars) | Allowed as secondary only; still one section per chunk; no mixing with other attributes |

---

## Phase 2 — Index and Retrieve

**Objective:** Embed the current 50 processed chunks, resolve scheme/attribute into metadata filters, and retrieve with the §4.5 confidence gate. Embeddings disambiguate *within* a filtered subset; they do not replace the resolver.

### Corpus inputs (from `data/processed/` — do not re-derive)

| Fact | Value | Index / retrieve implication |
| --- | --- | --- |
| Index size | **50** chunks (`chunks.jsonl`): **30 primary** + **20 secondary** | Tiny index; exact / brute-force search is fine |
| Per scheme | 10 chunks each (6 primary attrs + 4 narrative sections) | After `scheme_id` filter, candidate pool ≤ 10 |
| Primary text | Short labeled facts (~64–120 chars); unique expense/benchmark/category; colliding SIP / riskometer | Metadata filter mandatory; vectors alone cannot separate identical SIP/risk values |
| Secondary text | Objective / tax / stamp short; `fund_managers` longest (~487–908 chars) | Still well under BGE 512-token limit; one section = one chunk |
| Required metadata | Every chunk has `scheme_id`, `attribute`, `retrieval_role`, `section`, `source_url`, `last_updated` | Fail index build if any of those are missing |
| Source of truth | `data/processed/chunks.jsonl` (or per-scheme `*.chunks.json`) | Index **only** these files; never re-chunk HTML here |

### Embedding model decision: use **bge-small**, not bge-large

| Option | Dims / size | Verdict for this corpus |
| --- | --- | --- |
| **`BAAI/bge-small-en-v1.5`** (default) | 384-d · ~33M params · ~130 MB · CPU-friendly | **Required default.** Enough for short labeled facts + scheme-scoped search |
| `BAAI/bge-large-en-v1.5` | 1024-d · ~335M params · ~1.3 GB | **Not required.** ~10× heavier for ~2 MTEB retrieval points; no win on a 50-chunk, metadata-filtered FAQ |

**Why small is enough here**

1. Retrieval is **filter-first**: resolved `scheme_id` (and usually `attribute` / `retrieval_role`) shrinks the search space before cosine ranking.
2. Primary chunks are template sentences (“…expense ratio (TER) is 0.73%”), not long passages — small models handle this well.
3. Cross-scheme traps (same SIP/risk/stamp text shape) are solved by **metadata + `scheme_name` in `text`**, not by a larger embedding space.
4. Demo / bootcamp machines stay CPU-local without a GPU.

Pin `EMBEDDING_MODEL=BAAI/bge-small-en-v1.5`. Do not switch to large unless Phase 2 golden retrieval fails *after* filters and smoke checks prove the miss is embedding quality (unlikely on this corpus). Prefer fixing filters / chunk text over upgrading the model.

**BGE usage notes**

- Embed **chunk `text` only** at index time (no instruction prefix on passages).
- At query time, use the BGE instruction prefix (`Represent this sentence for searching relevant passages: `) consistently in smoke tests and production (`EMBEDDING_QUERY_INSTRUCTION=true`).
- Cosine similarity on this index (normalized vectors, Chroma `hnsw:space=cosine`, score = `1 - distance`) lands roughly:
  - **Correct named asks:** ~0.83–0.94
  - **Paraphrases (e.g. “TER”):** ~0.83
  - **Scheme-less ambiguous asks:** ~0.64–0.68 (near-ties across schemes)
  - **Nonsense under a tight filter:** ~0.48–0.52
- Do **not** leave `MIN_RETRIEVAL_SCORE` at a generic 0.45 on this corpus — that accepts nonsense when the filter collapses to one candidate. Target **0.55–0.60** after Task 3/4 calibration (default starting point: **0.55**).

### Live index findings (`data/index/`, 50 vectors) — retrieval strategy input

Measured with `BAAI/bge-small-en-v1.5` against the built Chroma index (same embedder as online).

| Observation | Evidence | Strategy implication |
| --- | --- | --- |
| Named factual asks rank correctly even **unfiltered** | Large Cap expense, Mid Cap exit load, Small Cap SIP, Silver objective all top-1 unfiltered (~0.85–0.90) | Embeddings + `scheme_name` in chunk text are strong; filters are still the safety rail, not a crutch for a weak model |
| Cross-scheme near-misses stay close | Unfiltered runners are usually the **same attribute on another scheme** (expense Multi Cap 0.86 vs Large Cap 0.90; SIP gap top1–top2 ≈ **0.01**) | **Never answer on `attribute`-only or global top-k.** `scheme_id` filter is mandatory when the scheme is known |
| Scheme-less questions are near-ties | “What is the expense ratio?” → five expense chunks ≈ 0.64–0.68 | Unknown / unresolved scheme → **insufficient context**; do not pick a winner |
| Tight filter ⇒ often **exactly one** hit | `scheme_id` + `attribute` + `retrieval_role` returns a single chunk | Top-k ranking barely matters on the primary path; the **score gate** is the refuse path |
| Nonsense still returns that one chunk | Filtered nonsense vs Large Cap expense ≈ **0.48** | Gate must sit **above ~0.52** and **below ~0.83** (weakest good paraphrase seen) |
| Scheme-only fallback works when attribute is null | “expense ratio of HDFC Large Cap” under scheme-only: expense 0.85 ≫ category/risk ~0.78 | If attribute unresolved but scheme known: search within scheme (`top_k=3–4`), take best primary hit if score ≥ gate |
| Secondary can appear as runner-up under scheme-only | Mid Cap exit-load ask: stamp-duty narrative ~0.79 as #2 | When attribute is known, **always** pin `retrieval_role` (+ `section` for narrative). Do not blend primary + secondary |
| Attr-only is unsafe | Attr-only expense returns correct Large Cap first, then other schemes’ expense at 0.86+ | Attr-only may assist debugging only; **not** a production filter without `scheme_id` |

### Retrieval strategy (Task 3 contract — update retriever to match)

**Filter ladder (apply in order):**

```text
1. scheme_id unresolved?     → return no context (do not search corpus-wide)
2. attribute in primary set? → where: scheme_id + attribute + retrieval_role=primary
                               n_results = 1 (or TOP_K but expect 1)
3. narrative / section ask?  → where: scheme_id + attribute=narrative + retrieval_role=secondary
                               + section when known (objective/tax/managers/stamp_duty)
                               n_results = 1–3
4. scheme known, attr null?  → where: scheme_id only
                               n_results = TOP_K (3–4); prefer primary over secondary
                               if top score < gate → no context
5. else                      → no context
```

**Hard rules**

1. Embed the query with the **same** `bge-small-en-v1.5` + instruction setting used at index time.
2. **Always** apply `scheme_id` when resolved. Never return another scheme’s chunk.
3. Primary path never blends secondary narrative.
4. After filters, if best cosine `< MIN_RETRIEVAL_SCORE` → empty context (Phase 3 insufficient-context template; no generator).
5. `lock_in` / `statements` while unavailable: resolver may emit the attribute, but index has no vector → empty hits → insufficient context (do not invent).
6. Comparison / multi-scheme questions are out of scope at classifier time (Phase 3); retriever must not be asked to merge two `scheme_id`s.

**Recommended defaults after this calibration**

| Knob | Value | Why |
| --- | --- | --- |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Confirmed on live index |
| `EMBEDDING_QUERY_INSTRUCTION` | `true` | Matches measured scores |
| `TOP_K` | `4` | Used for scheme-only fallback; primary path effectively uses 1 |
| `MIN_RETRIEVAL_SCORE` | **`0.55`** (tune 0.55–0.60 in Task 4) | Rejects filtered nonsense (~0.48–0.52); keeps paraphrases (~0.83+) |

**Verify helper:** `python scripts/verify_embeddings.py` (raw cosine + filtered retrieve). Re-run after any threshold or filter change.

### Tasks

1. **Index** (`src/ingest/index.py`)
   - Load `data/processed/chunks.jsonl`.
   - Embed each chunk’s `text` with `BAAI/bge-small-en-v1.5` (via sentence-transformers or equivalent).
   - Upsert into **Chroma** under `data/index/` (preferred over FAISS here because Phase 1 already depends on rich metadata filters: `scheme_id`, `attribute`, `retrieval_role`, `section`). FAISS remains acceptable only if metadata filtering is implemented outside the index.
   - Persist metadata needed online: `chunk_id`, `scheme_id`, `scheme_name`, `attribute`, `section`, `retrieval_role`, `value`, `source_url`, `factsheet_url`, `last_updated`.
   - Fail the build if any chunk is missing `scheme_id`, `attribute`, `source_url`, or `retrieval_role`, or if the count ≠ 50 for the current corpus.
2. **Resolver** (`src/rag/resolver.py`)
   - This is the Scheme Resolver box in the online diagram.
   - Input is the classifier JSON (`scheme_id`, `attribute`).
   - Output is a metadata filter + retrieval mode matching the **filter ladder** above. Unknown scheme → do not search the whole corpus blindly; return insufficient context.
   - Keyword aliases (“midcap”, “large cap direct”, “silver etf”) may backfill a null `scheme_id` before the filter is applied. Aliases are a safety net, not the primary parser.
3. **Retriever** (`src/rag/retriever.py`) — implement the **Retrieval strategy** section (live-index contract)
   - Wire the filter ladder; primary path `n_results=1` (or take top-1 of TOP_K); scheme-only fallback uses `TOP_K=3–4` and prefers `retrieval_role=primary`.
   - Apply `MIN_RETRIEVAL_SCORE` (start **0.55**) as the confidence gate.
   - Do not use attribute-only or unfiltered search in production.
4. **Smoke checks** — re-run after Task 3 against `data/index/`
   - Expense ratio, exit load, and minimum SIP for at least three schemes (primary hits).
   - One benchmark or category query (discriminative fields).
   - One secondary query (e.g. investment objective or stamp duty) that must not override a primary expense-ratio ask.
   - A Large Cap question must not return a Small Cap chunk.
   - A colliding SIP/riskometer ask still returns the **resolved** scheme’s chunk only.
   - One nonsense / below-gate case under a tight filter must return **no** context (validates threshold ≥ ~0.55).
5. **Tests**
   - `tests/test_retriever.py` with golden `(query → scheme_id, attribute [, section])` cases, including one below-threshold case that must return no context and one cross-scheme trap.
   - Align fixture expectations with the calibrated gate and filter ladder (not the old 0.45 default).

### Target files

```text
src/ingest/index.py
src/rag/resolver.py
src/rag/retriever.py
data/index/
tests/test_retriever.py
tests/fixtures/golden_retrieval.json
```

### Exit criteria

- [x] Index builds only from `data/processed/chunks.jsonl` and contains **50** vectors for the current corpus
- [x] `EMBEDDING_MODEL` is `BAAI/bge-small-en-v1.5` (chat model is a different config key)
- [x] Retriever implements the live-index **filter ladder** (scheme required; no attr-only / global search)
- [x] `MIN_RETRIEVAL_SCORE` calibrated to **~0.55–0.60** so filtered nonsense returns no context while paraphrases still hit
- [x] Seeded factual queries hit the correct scheme and attribute under metadata filters
- [x] Primary attribute asks do not return secondary narrative chunks
- [x] A low-score / nonsense query returns no context
- [x] Retrieval tests pass (≥5 queries, including one cross-scheme trap and one SIP/risk collision case)

### Risks

| Risk | Mitigation |
| --- | --- |
| Identical SIP / riskometer / stamp-duty text shapes (top1–top2 gap as low as ~0.01) | Mandatory `scheme_id` filter; never global or attribute-only top-k for answers |
| Over-retrieving narrative when a primary field exists | Filter `retrieval_role=primary` + `attribute` first; scheme-only fallback prefers primary |
| Tight filter returns exactly one chunk, so weak queries still “match” | Score gate ~0.55–0.60; nonsense ~0.48 must refuse |
| Threshold too low (e.g. 0.45) or copied from another model | Calibrate on *this* index bands (good ≥0.83, nonsense ≤0.52) |
| Temptation to “fix” with bge-large | Unneeded: named asks already top-1 unfiltered; fix filters/threshold first |

---

## Phase 3 — Guardrails and Generation

**Objective:** Run the online path from architecture §4.3. **Groq `openai/gpt-oss-120b`** classifies and writes sentences. Code decides whether those sentences may be shown. Respect Groq free-tier caps (30 RPM · 1K RPD · 8K TPM · 200K TPD): short prompts, rule pre-check for advisory/comparison, no generator on refusals.

### Pipeline

```text
normalize
  → length check
  → PII gate (regex, no LLM, no logging of the raw match)
  → structured LLM call: intent + scheme_id + attribute
  → branch
       pii / advisory / out_of_scope / comparison → refusal template
       performance → factsheet URL from the manifest only
       factual → resolve → retrieve
            low confidence → insufficient-context template
            else → generator → formatter
                 fail once → regenerate with a stricter prompt
                 fail again → safe refusal
```

Comparison questions (“which is better”, “compare large cap and mid cap”, “which expense ratio is lower”) take the advisory refusal path. One answer is allowed one citation, so a comparison is out of policy even when both facts exist in the corpus.

### Tasks

1. **PII gate** (`src/guardrails/pii.py`)
   - Block PAN, Aadhaar, account numbers, OTP-like codes, emails, and phone numbers.
   - Do not log the raw string. Do not include the user text in the LLM prompt.
2. **Classifier** (`src/rag/classifier.py`)
   - One structured call via Groq OpenAI-compatible API (`LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-120b`, `GROQ_API_KEY`).
   - Labels: `factual`, `advisory`, `performance`, `out_of_scope`. PII is already handled and is not an LLM label.
   - A short rule pre-check may short-circuit obvious advisory phrases (“should I invest”, “which fund is better”) so those never reach generation (saves Groq quota).
   - Validate the JSON against the closed enums. Invalid JSON → one retry, then `out_of_scope` refusal.
3. **Templates** (`src/guardrails/prompts.py`, `src/guardrails/advice.py`)
   - System policy from architecture §8.1.
   - Advisory refusal with exactly one of the configured AMFI or SEBI links.
   - Performance text that only points at `factsheet_url` from the manifest. If the scheme is unknown, refuse instead of guessing a factsheet.
   - Insufficient-context text from architecture §8.2.
4. **Generator** (`src/rag/generator.py`)
   - Same Groq model (`openai/gpt-oss-120b`); temperature 0.1 (within the architecture range 0–0.2).
   - Prompt contains the system policy, the retrieved chunk text, and the user question — keep context short for the 8K TPM cap.
   - Instruct the model to write at most 3 sentences and to use only the chunk text.
   - The model does **not** choose the URL or the date. Those are attached later.
   - If the chunk attribute is `unavailable`, do not generate a number. Return the insufficient-context path.
5. **Formatter** (`src/rag/formatter.py`)
   - Count sentences (≤3).
   - Set `citation_url` to the retrieved chunk’s `source_url`. Discard any URL the model wrote.
   - Set the footer from the chunk’s `last_updated`: `Last updated from sources: YYYY-MM-DD`.
   - Reject advice language, including softer forms a stronger model tends to add: “you should”, “recommend”, “better fund”, “suitable”, “good choice”, “consider investing”, “outperform”.
   - Grounding check: every numeric token and every explicit policy phrase in the answer must appear in the retrieved chunk text.
   - On failure, regenerate once with a stricter prompt that includes the validator’s reason. A second failure returns the safe refusal. No third call.
6. **Orchestrator** (`src/rag/pipeline.py`)
   - Wire the pipeline above.
   - Response schema from architecture §4.2:

```json
{
  "type": "answer | refusal | factsheet_redirect",
  "text": "string (max 3 sentences for answers)",
  "citation_url": "https://...",
  "last_updated": "YYYY-MM-DD",
  "disclaimer": "Facts-only. No investment advice."
}
```

7. **Tests** — [x]
   - Classifier fixtures (`tests/fixtures/classifier_cases.json`): paraphrases + comparison/advisory rules + LLM mocks
   - Formatter cases (`tests/fixtures/formatter_cases.json`): extra URL, missing footer, 4 sentences, ungrounded number, “this is a good choice”
   - PII cases prove the LLM client is never constructed/called via `pipeline.ask`
   - CLI check table (`tests/fixtures/cli_checks.json` + `tests/test_phase3_cli_checks.py`)

### Target files

```text
src/guardrails/pii.py
src/guardrails/advice.py
src/guardrails/prompts.py
src/rag/classifier.py
src/rag/generator.py
src/rag/formatter.py
src/rag/pipeline.py
tests/test_classifier.py
tests/test_formatter.py
tests/test_pii.py
```

### Exit criteria

- [x] Advisory and comparison questions refuse with an educational link and never call the generator
- [x] Performance questions return only the manifest factsheet link (null factsheet → refuse, no invented URL)
- [x] Factual answers are ≤3 sentences, grounded, and carry the chunk URL and chunk date
- [x] A low-confidence retrieval does not call the generator
- [x] PII is blocked before any LLM call and is not logged
- [x] Invalid model JSON cannot produce an answer
- [x] Unit tests for classifier, formatter, PII, and pipeline pass

### CLI checks before UI work

| Query | Expected type | Generator called? |
| --- | --- | --- |
| What is the expense ratio of HDFC Large Cap Fund – Direct Growth? | `answer` | Yes |
| Should I invest in HDFC Mid Cap? | `refusal` | No |
| Which is better, HDFC Large Cap or Mid Cap? | `refusal` | No |
| What are the 3-year returns of HDFC Small Cap? | `factsheet_redirect` | No |
| My PAN is ABCDE1234F, what is the exit load? | `refusal` | No |

---

## Phase 4 — UI and README

**Objective:** Minimal interface from architecture §4.1, plus the README deliverable. No accounts, no chat database, no portfolio tools.

### Tasks

1. **UI** (`src/ui/app.py`)
   - Welcome message that names the facts-only HDFC scheme assistant.
   - Three example questions that submit into the same pipeline as typed questions.
   - Disclaimer always visible: `Facts-only. No investment advice.`
   - Show `text`, the citation as a link, and the last-updated footer.
   - Render `refusal` and `factsheet_redirect` distinctly from factual answers so a refusal is not styled as a fact.
2. **Wire-up**
   - The UI calls `pipeline.ask(query)` and stores nothing about the user.
   - Query text is not written to disk.
3. **Demo paths**
   - One factual answer, one advisory refusal, one factsheet redirect.
4. **README**
   - Setup: venv, install, copy `.env.example`, ingest, run the UI.
   - Selected AMC and the five schemes.
   - Short architecture overview linking to `Docs/architecture.md` and this plan.
   - Known limitations from architecture §14.
   - Disclaimer snippet.
   - State `LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-120b`, and `EMBEDDING_MODEL` by env-var name, not by pasting keys.

Streamlit-embedded orchestration is enough. Add FastAPI `POST /ask` only if a separate client needs it. The response schema stays the same either way.

### Example questions

1. What is the expense ratio of HDFC Large Cap Fund – Direct Growth?
2. What is the exit load for HDFC Mid Cap Fund – Direct Growth?
3. What is the minimum SIP amount for HDFC Small Cap Fund – Direct Growth?

### Exit criteria

- [x] Welcome, three examples, and the disclaimer are visible without scrolling past the answer
- [x] Examples and typed questions use the same pipeline
- [x] Citation and last-updated render for factual answers
- [x] README covers setup, AMC and schemes, architecture, limitations, and the disclaimer
- [x] The UI has no login, history store, or analytics on personal data

---

## Phase 5 — Evaluation Hardening

**Objective:** Prove architecture §11 against Groq `openai/gpt-oss-120b`. Fluent models fail by sounding helpful, so the suite includes paraphrases and soft advice, not only obvious keywords. Prefer mocked unit tests for bulk cases; reserve live Groq calls for a small golden smoke set so evaluation stays under the 1K RPD / 200K TPD caps.

### Tasks

1. **Golden factual suite**
   - Build questions from processed JSON, one per core field that is not `unavailable`.
   - Assert the retrieved `scheme_id` and `attribute`, that the answer’s numbers appear in the chunk, and that `citation_url` is on the manifest allowlist.
2. **Refusal suite**
   - Direct advice, soft advice (“is this a good fund for a beginner?”), and comparisons.
   - Performance asks (returns, CAGR, “how has it done”) must be `factsheet_redirect` and must not contain a computed number.
   - Out-of-scope (other AMC, unrelated topic) must refuse.
3. **Formatting suite**
   - Sentence count, exactly one allowlisted URL, footer date equal to the chunk date rather than “today”.
4. **PII suite**
   - PAN, Aadhaar, phone, email, OTP. Assert the LLM client received no call.
5. **Confidence suite**
   - A nonsense factual-looking question returns insufficient context and does not invent a fact.
6. **Manual UX checklist**
   - Welcome, examples, disclaimer, citation, footer, refusal wording is polite and states the facts-only limit.
7. **Fix loop**
   - Adjust the threshold, the closed-enum prompt, or extractors. Re-ingest when a wrong fact comes from extraction, not from the prompt.
   - Re-run ingest before the demo so `last_updated` is current (architecture §10).

### Target files

```text
tests/fixtures/golden_factual.json
tests/fixtures/refusal_cases.json
tests/test_e2e_compliance.py
```

### Exit criteria

- [x] Factual answers match extracted fields and cite an allowlisted URL
- [x] Advisory, soft-advice, and comparison cases refuse
- [x] Performance cases redirect to the factsheet and do not calculate
- [x] PII never reaches the model
- [x] Low-confidence and `unavailable` fields do not produce a guessed fact
- [x] UI checklist passes

---

## Phase 6 — Automated & On-Demand Data Refresh (Scheduler)

**Objective:** Automate daily corpus refreshes at **10:30 AM IST** via GitHub Actions and expose a **Refresh Data** button in the Streamlit UI so users can trigger the scheduler on demand without storing any user identity or PII.

### Tasks

1. **GitHub Actions workflow** (`.github/workflows/refresh-data.yml`)
   - Schedule with `cron: '0 5 * * *'` (05:00 UTC = **10:30 AM IST** daily) and enable `workflow_dispatch` for manual/API-triggered runs.
   - Install Python dependencies, run `python -m src.ingest` and `python -m src.ingest.index --smoke`.
   - Commit and push updated artifacts (`data/raw/`, `data/processed/`, `data/manifest.json`, `data/index/`) only when changes are detected (`git diff --quiet` guard), using `GITHUB_TOKEN` with `contents: write`.
   - Configure `concurrency` group so overlapping scheduled and manual runs do not collide.
2. **On-demand refresh trigger module** (`src/ingest/scheduler.py`)
   - Implement a helper to dispatch `.github/workflows/refresh-data.yml` via the GitHub Actions REST API (`POST /repos/{owner}/{repo}/actions/workflows/{workflow_id}/dispatches`) using `GITHUB_TOKEN`, `GITHUB_REPO`, and `GITHUB_WORKFLOW_ID` from environment variables.
   - Support a local fallback mode (running `python -m src.ingest` + `python -m src.ingest.index` directly) when GitHub dispatch env vars are not configured, with a simple cooldown/lock to prevent duplicate concurrent runs.
   - Update `.env.example` and `src/config.py` with the optional GitHub Actions dispatch settings (`GITHUB_TOKEN`, `GITHUB_REPO`, `GITHUB_WORKFLOW_ID`, `GITHUB_REF`). Never commit tokens.
3. **UI refresh button** (`src/ui/app.py`, `src/ui/components.py`)
   - Add a **Refresh Data** button in the minimal UI header/sidebar alongside the current `Last updated` date from `data/manifest.json`.
   - On click, invoke `scheduler.trigger_refresh()` and show clear, non-blocking status feedback (e.g., workflow dispatched with link to GitHub Actions runs, local refresh completed, or actionable error if misconfigured).
   - Keep the UI session-less and PII-free.
4. **Tests & README**
   - Add unit tests (`tests/test_scheduler.py`) mocking the GitHub Actions dispatch API (success, auth error, missing config fallback) and validating the workflow YAML cron (`0 5 * * *`) and `workflow_dispatch` trigger.
   - Document the daily 10:30 AM IST scheduler, required GitHub Actions secrets/permissions, and the UI refresh button in `README.md`.

### Target files

```text
.github/workflows/refresh-data.yml
src/ingest/scheduler.py
src/config.py
src/ui/app.py
src/ui/components.py
.env.example
tests/test_scheduler.py
README.md
```

### Exit criteria

- [x] `.github/workflows/refresh-data.yml` has `cron: '0 5 * * *'` (10:30 AM IST) and `workflow_dispatch`
- [x] Workflow runs `python -m src.ingest` and `python -m src.ingest.index` cleanly and commits only when data changes
- [x] UI displays a **Refresh Data** button that triggers the scheduler (GitHub Actions dispatch or local fallback) with clear status feedback
- [x] No GitHub token or secret is committed to git; UI remains session-less and PII-free
- [x] `tests/test_scheduler.py` passes

---

## Suggested build order

| Day | Phase | Milestone |
| --- | --- | --- |
| 1 | 0 and start of 1 | Skeleton, model config, five pages snapshotted |
| 2 | 1 | Field extracts, chunks, coverage table |
| 3 | 2 | Index, resolver, retriever, confidence gate |
| 4 | 3 | Structured classifier, generator, formatter envelope |
| 5 | 4 | Streamlit UI and README |
| 6 | 5 | Compliance suite, including soft advice, then demo re-ingest |
| 7 | 6 | GitHub Actions 10:30 AM IST scheduler + UI Refresh Data button |

Phase exit criteria override the calendar. If extraction coverage is thin, stay on Phase 1.

---

## Definition of done

1. Offline ingest covers all 5 HDFC schemes, with missing fields marked unavailable.
2. Groq `openai/gpt-oss-120b` is used only for structured routing and for sentences grounded in retrieved chunks.
3. Factual answers have at most 3 sentences, exactly one allowlisted citation, and a footer date taken from the chunk.
4. Advisory, comparison, and performance queries never get an opinion or a calculated return.
5. PII is blocked before any model call and is not stored.
6. The UI shows a welcome, three examples, and `Facts-only. No investment advice.`
7. The README documents setup, the AMC and schemes, the architecture, limitations, and the disclaimer.
8. Phase 5 suites pass.
9. Daily 10:30 AM IST GitHub Actions scheduler and on-demand UI **Refresh Data** trigger work and pass Phase 6 checks.

---

## Out of scope

- Investment advice, rankings, or return calculations
- Answering from the LLM’s pretrained knowledge when retrieval misses
- User accounts, KYC, portfolio sync, OTP flows, or chat history
- Blogs, forums, and other aggregators beyond the five allowlisted Groww pages
- A sixth scheme or another AMC, unless the corpus allowlist is updated on purpose
- Using the chat model as the embedding model

---

## Traceability

| Implementation phase | Architecture reference |
| --- | --- |
| Phase 0 | §6 Tech stack, §7 Repository structure, §12 Deployment |
| Phase 1 | §4.8 Ingestion, §4.9 metadata schema, §10 Freshness, offline diagram |
| Phase 2 | §4.5 Retriever, online diagram Scheme Resolver, §4.9 Vector store |
| Phase 3 | §4.3 Orchestrator, §4.4 Classifier, §4.6 Generator, §4.7 Formatter, §5 Flows, §8 Prompts, §9 Compliance |
| Phase 4 | §4.1 UI, §4.2 response schema, problem-statement README deliverable |
| Phase 5 | §11 Evaluation, §13 Risks, success criteria |
| Phase 6 | §3 Offline Ingestion & Scheduler, §4.1 UI, §10 Freshness & Source Integrity, §12 Deployment |

---

## Next action

Phases 0–5 are complete and verified. Proceed to **Phase 6** to implement `.github/workflows/refresh-data.yml`, `src/ingest/scheduler.py`, and the UI **Refresh Data** button.
