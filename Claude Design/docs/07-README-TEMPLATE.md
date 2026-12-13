# FundFacts: Facts-only Mutual Fund FAQ Assistant

> **Facts-only. No investment advice.**

FundFacts answers objective questions about five HDFC Mutual Fund Direct Growth schemes in at most three sentences, with one source link and a "last updated" date. It politely declines advisory questions.

## Selected AMC and schemes
**AMC:** HDFC Asset Management Company (HDFC Mutual Fund)

| Scheme | Category |
|---|---|
| HDFC Large Cap Fund – Direct Growth | Equity · Large Cap |
| HDFC Mid Cap Fund – Direct Growth | Equity · Mid Cap |
| HDFC Small Cap Fund – Direct Growth | Equity · Small Cap |
| HDFC Multi Cap Fund – Direct Growth | Equity · Multi Cap |
| HDFC Silver ETF FoF – Direct Growth | Fund of Funds |

## Setup
```bash
git clone <repo> && cd fundfacts
cp .env.example .env            # add LLM_API_KEY, ADMIN_TOKEN
make install                    # backend venv + frontend deps
make ingest                     # fetch sources, build facts + vector store
make dev                        # API on :8000, UI on :5173
make test                       # unit + eval suite
```

## Architecture (hybrid, structured-first RAG)
<diagram from 03-ARCHITECTURE.md §1>

- **Ingestion:** official pages and PDFs plus the provided scheme pages → structured facts (with verbatim excerpts) + chunked embeddings in ChromaDB. Daily refresh at 10:30 IST, with atomic swap.
- **Answering:** PII check → intent router → structured lookup or RAG → validator → code-added citation and footer.
- **Guardrails:** advisory/comparison/prediction refusal, performance → factsheet only, number grounding, URL allowlist, ≤ 3 sentences.

## Source policy
<T1/T2 table from 03 §2, with the confirmed URLs>

## Evaluation
<paste eval_report.md scorecard>

## Known limitations
- Covers only five schemes and the fact types listed; other questions get a "couldn't verify" or out-of-scope response.
- Data is as fresh as the last successful refresh (shown in the UI); intra-day changes (e.g. TER revisions) may lag by up to a day.
- The Groww pages are a provided corpus, not an official source; where official pages omit a fact, the answer cites Groww and says so.
- Scraping depends on page structure; a layout change on a source site can break a parser until it's updated (the run summary flags missing fields).
- Intent classification is rule- plus model-based; unusual phrasings can be misrouted. The router defaults to the conservative (refuse) path.
- No personal account features by design; no PII is accepted or stored.
- English only.

## Disclaimer
Facts-only. No investment advice. Mutual fund investments are subject to market risks; read all scheme-related documents carefully. FundFacts is an educational project and is not affiliated with HDFC AMC, Groww, AMFI or SEBI.
