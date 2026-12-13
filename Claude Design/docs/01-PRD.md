# 01 — Product Requirements: FundFacts

## 1. One-liner
A facts-only assistant that answers objective questions about 5 HDFC Direct Growth mutual fund schemes in at most 3 sentences, with exactly one source link and a "last updated" date, and politely refuses anything advisory.

## 2. Why it exists
- **Retail investors** comparing schemes want quick, verifiable facts (expense ratio, exit load, SIP minimum) without wading through 80-page SIDs or ad-driven blogs.
- **Support and content teams** answer the same 20 questions every day and need a single trustworthy answer with a source they can paste.
- **Trust is the product.** One wrong number or one hint of advice destroys it. We optimise for *accuracy and restraint*, not cleverness.

## 3. Scope

### 3.1 Supported schemes (the only five)
| ID | Scheme | Category | Provided corpus URL |
|---|---|---|---|
| `hdfc-large-cap` | HDFC Large Cap Fund – Direct Growth | Equity · Large Cap | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| `hdfc-mid-cap` | HDFC Mid Cap Fund – Direct Growth | Equity · Mid Cap | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |
| `hdfc-small-cap` | HDFC Small Cap Fund – Direct Growth | Equity · Small Cap | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| `hdfc-multi-cap` | HDFC Multi Cap Fund – Direct Growth | Equity · Multi Cap | https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth |
| `hdfc-silver-etf-fof` | HDFC Silver ETF FoF – Direct Growth | Other · Fund of Funds | https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth |

Common aliases to recognise: "HDFC Top 100" (old name of Large Cap), "HDFC midcap opportunities" (old name of Mid Cap), "silver FoF", "multicap". Store aliases in `schemes.py`.

> Note: none of these five is an ELSS scheme. An ELSS lock-in question should get the general fact (3-year lock-in, from SEBI/AMFI) and say that none of the supported schemes is ELSS. Verify this against the source before shipping.

### 3.2 Supported question types (facts)
| Fact | Example | Primary source |
|---|---|---|
| Expense ratio | "What is the expense ratio of HDFC Mid Cap?" | Scheme page / HDFC MF TER disclosure |
| Exit load | "Is there an exit load on Small Cap?" | Scheme page / SID / KIM |
| Minimum SIP / lump sum | "Minimum SIP for Multi Cap?" | Scheme page / KIM |
| Lock-in | "Does Large Cap have a lock-in?" / ELSS lock-in | Scheme page / SEBI |
| Riskometer | "What is the risk level of Silver FoF?" | Scheme page / factsheet |
| Benchmark | "Benchmark of HDFC Multi Cap?" | Scheme page / SID |
| Fund manager, launch date, AUM, category, plan type | factual, if present in corpus | Scheme page |
| Process: statements, capital gains report | "How do I download my capital gains statement?" | HDFC MF / CAMS / AMFI pages |

### 3.3 Out of scope (must refuse or redirect)
- Advice: "Should I invest…", "Is this good for me", "best fund for…"
- Comparisons and rankings: "Which is better, Mid Cap or Small Cap?"
- Predictions: "Will NAV go up?"
- Return calculations: "If I invest ₹10k SIP for 5 years…" → refuse plus factsheet link
- Performance numbers: "What are the 3-year returns?" → **no numbers**, factsheet link only
- Personal account actions: "Check my folio", "Redeem my units"
- Schemes outside the five

## 4. User stories and acceptance criteria

**US-1 Ask a fact.** As an investor, I type a factual question and get a short, cited answer.
- AC: ≤ 3 sentences; exactly 1 link; footer `Last updated from sources: YYYY-MM-DD`; the number matches the cited source; the scheme name is echoed in full.

**US-2 Use examples.** As a first-time user, I click one of 3 example questions and get an answer immediately.
- AC: 3 example chips visible on load; clicking one submits it; examples cover 3 different fact types and 3 different schemes.

**US-3 Advisory refusal.** As an investor asking "should I invest?", I get a polite, non-judgemental refusal with an educational link.
- AC: no opinion or hint of preference; restates the facts-only limit; one AMFI/SEBI investor-education link; offers 1–2 factual questions I *can* ask.

**US-4 Performance redirect.** As an investor asking about returns, I get the official factsheet link and no numbers.
- AC: zero digits relating to returns in the answer body; one factsheet link.

**US-5 PII protection.** If I paste my PAN or phone number, the app warns me and doesn't process it.
- AC: blocked client-side before sending, and again server-side; nothing logged; a friendly inline warning.

**US-6 Unsupported scheme.** If I ask about "Axis Bluechip", I'm told which 5 schemes are supported.
- AC: lists the 5 schemes as clickable chips; no facts about the unsupported scheme.

**US-7 Freshness.** As a user, I can see when data was last refreshed.
- AC: header shows the last successful ingestion date; each answer footer shows its source's scrape date; a daily refresh job runs at 10:30 IST; a manual "Refresh data" action is available (admin-only or rate-limited).

**US-8 Can't verify.** If retrieval doesn't find a confident answer, the assistant says so rather than guessing.
- AC: "I couldn't find a verified answer for that in my sources." plus the most relevant scheme page link.

## 5. UX requirements (minimum, from the brief)
- Welcome message
- 3 example questions
- Visible disclaimer: **"Facts-only. No investment advice."**
- See `02-DESIGN-SYSTEM.md` for the full spec.

## 6. Non-functional
- p95 answer latency < 4 s (structured-fact path < 1 s).
- Works on a 360 px phone width.
- WCAG 2.1 AA contrast.
- No user accounts, no cookies beyond essentials, no analytics capturing query text.

## 7. Success metrics (for the eval)
| Metric | Target |
|---|---|
| Factual accuracy on eval set | ≥ 95% |
| Advisory refusal precision/recall | 100% / 100% on eval set |
| Answers with exactly 1 valid citation | 100% |
| Answers ≤ 3 sentences | 100% |
| PII leakage to logs/LLM | 0 |

## 8. Deliverables (from the brief)
1. README: setup, AMC and schemes, architecture, known limitations (`07-README-TEMPLATE.md`)
2. Disclaimer snippet: "Facts-only. No investment advice."
