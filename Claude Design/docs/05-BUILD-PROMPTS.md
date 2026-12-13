# 05 — Build Prompts for Cursor (paste in order)

Use **Agent mode** with a Claude model. Start a **new chat per phase**. Each prompt names the docs to attach with `@`. Don't move on until "Done when" passes. Commit after every phase.

---

## Prompt 0: Audit and plan (run first, because you already have a working app)
```
@docs/01-PRD.md @docs/02-DESIGN-SYSTEM.md @docs/03-ARCHITECTURE.md @docs/04-GUARDRAILS.md

I already have a working version of this app in this repo. Read the four docs, then audit the existing code against them.

Give me:
1. A table: requirement → status (met / partial / missing) → file(s) → gap.
2. The current architecture vs the target in 03-ARCHITECTURE.md: what to keep, refactor, replace.
3. A phased migration plan that maps onto Prompts 1–10 in docs/05-BUILD-PROMPTS.md, flagging anything to skip because it already exists.
4. Every place where the LLM can currently write a URL, a footer or an unverified number.

Don't change any code yet.
```
**Done when:** you have the gap table and agree with the plan.

---

## Prompt 1: Scaffold and config
```
@docs/03-ARCHITECTURE.md @.cursor/rules/fundfacts.mdc

Create (or restructure into) the folder structure in §7 of 03-ARCHITECTURE.md.
- backend: FastAPI app with /api/health, pydantic-settings config, .env.example per §8, ruff + pytest set up.
- frontend: Vite + React + TS + Tailwind + lucide-react. Copy design/tokens.css into src/styles and wire the tokens into tailwind.config.ts as an `ff` colour namespace.
- FastAPI serves frontend/dist in production. Vite proxies /api in dev.
- A Makefile or npm scripts: `dev`, `ingest`, `test`, `build`.
Keep my existing logic files; move them rather than delete them, and tell me what moved where.
```
**Done when:** `make dev` shows a blank styled page and `/api/health` returns ok.

---

## Prompt 2: Schemes and source allowlist
```
@docs/01-PRD.md @docs/03-ARCHITECTURE.md

Implement backend/app/schemes.py (5 schemes, ids, full names, categories, aliases including old names like "HDFC Top 100") and backend/app/sources.py (T1/T2 allowlist per §2).

For T1 official URLs (HDFC MF scheme pages, KIM/SID, factsheets, AMFI, SEBI, statement/capital-gains pages): DO NOT guess deep links. Create the structure with clearly marked TODO_CONFIRM placeholders and print a checklist of URLs I need to confirm. Add an `is_allowed(url)` helper and tests.
```
**Done when:** you've filled in the confirmed URLs and the tests pass.

---

## Prompt 3: Ingestion and structured facts
```
@docs/03-ARCHITECTURE.md

Build backend/ingest per §4:
- fetch.py (httpx, retries, UA, raw snapshot to data/raw/<date>/)
- parse_groww.py: parse the __NEXT_DATA__ JSON first, with a text fallback. Write a small script that dumps the JSON keys of one page so we can find the right paths together; don't assume key names.
- parse_pdf.py for KIM/SID/factsheet PDFs
- extract_facts.py → SchemeFacts JSON per scheme, every field with source_url, tier, verbatim source_excerpt and scraped_at. Reject any value not found verbatim in its excerpt.
- chunk.py → ~500-token chunks with the scheme prefix, stable ids
- run.py → embeds with sentence-transformers (BAAI/bge-small-en-v1.5), upserts into Chroma via temp collection + atomic swap, updates meta.json only on success.
Add APScheduler: daily 10:30 Asia/Kolkata, plus POST /api/admin/refresh guarded by ADMIN_TOKEN.
Print a summary table after a run: scheme × field → value | tier | found?
```
**Done when:** `make ingest` prints a summary with every field filled or explicitly "not found", and you've spot-checked 5 values against the live pages.

---

## Prompt 4: PII and intent router
```
@docs/04-GUARDRAILS.md

Implement backend/app/pii.py and frontend/src/lib/pii.ts with identical patterns (§2), and backend/app/intent.py (§3: rules first, LLM classifier second, conservative precedence, out-of-scope scheme detection).
Write table-driven tests covering every example in §2, §3 and §9, plus 10 tricky negatives (e.g. "exit load 1%" should not trigger the account-number rule; "difference between exit load and lock-in" is FACT, not COMPARE).
```
**Done when:** all tests are green.

---

## Prompt 5: Answer pipeline
```
@docs/03-ARCHITECTURE.md @docs/04-GUARDRAILS.md

Implement llm.py (provider-agnostic, temp 0, JSON mode where available), facts_store.py, retriever.py, composer.py (system prompt exactly as in 04 §5), validator.py (all 7 checks in §6), formatter.py (§7), templates.py (copy exactly from §4) and pipeline.py orchestrating §1 of 04.
Expose POST /api/ask returning AskResponse, and GET /api/meta.
Structured path first; RAG only when (scheme, field) isn't in the facts store.
The LLM must never produce URLs or footers; the code adds them. Add a rate limit and make sure request bodies are never logged.
```
**Done when:** curl tests for 1 fact, 1 process, 1 refusal, 1 performance, 1 PII and 1 out-of-scope question all return the right `kind`, ≤ 3 sentences, and 1 citation.

---

## Prompt 6: UI shell and design system
```
@docs/02-DESIGN-SYSTEM.md @design/tokens.css
[attach a screenshot of the Design canvas mockup]

Rebuild the frontend to match 02-DESIGN-SYSTEM.md §7 and the attached mockup: DisclaimerBar, Header (with last-updated from /api/meta and a Refresh button), Hero with the rising-line + sunrise SVG, trust chips, AskCard, FactChips, ExampleCards (3, from /api/meta), SchemeStrip with RiskBadge, Footer.
Use only tokens (no raw hex), lucide-react icons (no icon fonts, which is the current bug: "info" and "menu_book" render as text), and the type scale. Make it responsive per §12 and accessible per §11.
```
**Done when:** it visually matches the mockup at 1280px and 375px, and Lighthouse accessibility ≥ 95.

---

## Prompt 7: Answer panel states
```
@docs/02-DESIGN-SYSTEM.md @docs/04-GUARDRAILS.md

Build AnswerPanel with every state in 02 §8 (fact, process, performance_redirect, refusal, out_of_scope, pii_blocked, cannot_verify, clarify, loading, error), driven by AskResponse.kind.
SourceChip shows icon, title, domain, and opens in a new tab with rel="noopener noreferrer". The footer line reads exactly "Last updated from sources: YYYY-MM-DD".
Suggestion chips re-ask. PII is checked client-side before sending, and the warning appears inline under the input.
Answer region is aria-live="polite". Add Vitest tests rendering each state from fixture JSON.
```
**Done when:** a Storybook-like `/dev/states` route (dev only) shows all states side by side.

---

## Prompt 8: Hardening
```
@docs/04-GUARDRAILS.md

Review the whole codebase as a sceptical compliance reviewer:
- Can any path return >3 sentences, 0 or 2+ links, a URL not in the allowlist, a number not in a source, or advice wording?
- Can PII reach logs, the LLM, or the retriever?
- What happens if ingestion fails halfway, the LLM times out, or Chroma is empty?
Fix every issue, add a regression test for each, and list what you changed.
```

---

## Prompt 9: Evaluation
```
@docs/06-EVAL-SET.md

Create backend/tests/test_pipeline_eval.py that runs every question in 06-EVAL-SET.md through the pipeline and asserts: expected kind, ≤ 3 sentences, exactly 1 citation in the allowlist, footer format, no advice words, grounding passes. For FACT rows with an expected value, assert the value appears.
Also write scripts/eval_report.py that prints a markdown scorecard (pass rate per category) to eval_report.md.
```
**Done when:** ≥ 95% fact accuracy, and 100% on refusal, PII, and format checks.

---

## Prompt 10: README and deploy
```
@docs/07-README-TEMPLATE.md @docs/03-ARCHITECTURE.md

Write README.md from the template using the real state of the code: setup, AMC and schemes, architecture diagram, source policy, known limitations, eval results from eval_report.md, and the disclaimer snippet.
Add a Dockerfile (single container, FastAPI serving the built frontend) and deploy notes for Render with a persistent disk.
```

---

## Handy one-liners for later
- *"Run the eval set and fix the 3 worst failures. Don't relax any guardrail to make a test pass."*
- *"This answer cited Groww but the KIM PDF has the same fact. Why didn't T1 win? Fix the citation ranking."*
- *"Compare the UI at 375px with the mockup screenshot I've attached and list every mismatch before fixing."*
