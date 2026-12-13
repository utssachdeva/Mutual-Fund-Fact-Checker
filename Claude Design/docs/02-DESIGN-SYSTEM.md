# 02 — Design System: "Steady Growth"

## 1. Design intent
Three feelings, in this order:
1. **Safety.** "This is careful, regulated, verified." Deep evergreen, generous whitespace, shield and check motifs, visible sources, nothing flashy.
2. **Hope.** "Investing is a path forward." One warm sunrise accent, a gently rising line motif, the sprout/growth icon, encouraging microcopy.
3. **Clarity.** "I got my answer in 5 seconds." Big readable type, one primary action, short answers, obvious citations.

**Personality:** a calm, knowledgeable bank relationship manager who never sells. Warm, precise, never hype.

**Avoid:** stock-ticker red/green, candlestick charts, "🚀 to the moon" energy, dark mode, gradients everywhere, emoji, red error styling for refusals.

## 2. Colour tokens (light theme only)
| Token | Hex | Use |
|---|---|---|
| `--ff-ground` | `#F6F8F6` | Page background (soft mint-grey, cleaner than cream) |
| `--ff-surface` | `#FFFFFF` | Cards, input, answer panel |
| `--ff-surface-sunk` | `#EEF3F0` | Chips, subtle wells |
| `--ff-border` | `#D7E0DB` | Card and input borders |
| `--ff-ink` | `#13261F` | Headings, primary text |
| `--ff-ink-muted` | `#4C5E56` | Body secondary, captions (6.6:1 on white) |
| `--ff-primary` | `#0D6B52` | "Evergreen": buttons, links, focus, brand (6.2:1 on white) |
| `--ff-primary-strong` | `#0A5541` | Button hover/pressed |
| `--ff-primary-soft` | `#E3F1EB` | Verified badges, selected chips, answer header tint |
| `--ff-sunrise` | `#F0A23A` | **Hope accent**: growth line, sparkle, hero sun. Decorative only, never text on white |
| `--ff-sunrise-soft` | `#FDF1DE` | Hope highlight wells, "tip" boxes |
| `--ff-sunrise-ink` | `#7A4A06` | Text on sunrise-soft (7.4:1) |
| `--ff-calm` | `#2D5F8B` | Refusal / info accent (gentle blue, not red) |
| `--ff-calm-soft` | `#E7EFF7` | Refusal card background |
| `--ff-caution-ink` | `#8A4B00` | PII warning text |
| `--ff-caution-soft` | `#FFF3E0` | PII warning background |

Rules: the sunrise accent appears at most 2–3 times per screen. Red is not in the palette. Riskometer levels use their own scale (§6).

## 3. Typography
- **Display / headings:** Manrope 700/800 (geometric and friendly, reads as modern fintech).
- **Body / UI:** Inter 400/500/600.
- **Numbers in answers:** Inter with `font-variant-numeric: tabular-nums`, weight 600, `--ff-ink`.
- **Meta (dates, source domain):** Inter 500, 12–13 px, `--ff-ink-muted`, uppercase tracking 0.04em for labels.

| Style | Size / line | Weight |
|---|---|---|
| Display (hero) | 44/52 desktop, 32/40 mobile | Manrope 800 |
| H2 | 24/32 | Manrope 700 |
| H3 / card title | 18/26 | Manrope 700 |
| Body L (answers) | 17/28 | Inter 400 |
| Body | 15/24 | Inter 400 |
| Caption / label | 13/18 | Inter 500 |
| Micro (badge) | 12/16 | Inter 600 |

## 4. Spacing, radius, elevation
- 4-pt scale: 4, 8, 12, 16, 20, 24, 32, 40, 56, 72.
- Radius: chips 999px, inputs and buttons 14px, cards 20px, hero panel 28px.
- Shadow (one level only): `0 1px 2px rgba(19,38,31,.04), 0 8px 24px rgba(19,38,31,.06)`.
- Max content width 960px; page padding 24px mobile, 40px desktop.

## 5. Iconography (lucide-react, stroke 1.75)
| Meaning | Icon | Where |
|---|---|---|
| Brand mark | `ShieldCheck` inside an evergreen rounded square | Header logo |
| Verified / sourced | `BadgeCheck` | Answer header, source chip |
| Hope / growth | `Sprout`, `TrendingUp` (decorative only) | Hero, empty state |
| Disclaimer | `Info` | Top disclaimer bar |
| Expense ratio | `Percent` | Fact chip |
| Exit load | `LogOut` | Fact chip |
| Minimum SIP | `Coins` | Fact chip |
| Lock-in | `Lock` | Fact chip |
| Riskometer | `Gauge` | Fact chip |
| Benchmark | `Target` | Fact chip |
| Statements | `FileDown` | Fact chip |
| Source link | `ExternalLink` | Citation |
| Last updated | `CalendarCheck` | Footer, header |
| Refresh | `RefreshCw` | Refresh button |
| Refusal | `HeartHandshake` or `Compass` | Refusal card |
| Learn more | `GraduationCap` | Educational link |
| PII warning | `ShieldAlert` | Inline warning |
| Privacy promise | `LockKeyhole` | Footer trust row |

**Never** use icon fonts (Material Symbols ligatures render as raw text when the font fails, which is the current bug).

## 6. Riskometer badge scale (SEBI's 6 levels)
| Level | Dot colour | Badge bg | Text |
|---|---|---|---|
| Low | `#2E8B57` | `#E6F4EC` | `#1E5C3A` |
| Low to Moderate | `#6BA368` | `#EDF6EA` | `#35602F` |
| Moderate | `#C9A227` | `#FBF4DC` | `#6B5410` |
| Moderately High | `#E08A2E` | `#FDEEDD` | `#7A4508` |
| High | `#D2693C` | `#FBE7DE` | `#7A3416` |
| Very High | `#B5523B` | `#F8E3DE` | `#6E2A1C` |
Always show the label text, not colour alone. Render as a pill with a 5-segment mini gauge.

## 7. Layout (single page, top to bottom)
1. **Disclaimer bar** (sticky, 40px): `Info` icon + **"Facts-only. No investment advice."** + "Answers come only from official and provided scheme sources." Background `--ff-primary-soft`, text `--ff-primary-strong`.
2. **Header:** brand mark + "FundFacts" + tagline chip "HDFC Mutual Fund · 5 Direct Growth schemes". Right side: `CalendarCheck` "Data updated 10 Dec 2026" + small ghost "Refresh" button.
3. **Hero (welcome):** Display line **"Clear facts. Confident decisions."** Sub-line: "Ask about expense ratios, exit loads, SIP minimums, riskometer levels, benchmarks or statements, and get a short answer with its official source." Decorative SVG on the right: a soft rising line ending in a small sunrise circle (sunrise accent), with a faint grid. Three trust chips beneath: `BadgeCheck` "Every answer cited", `CalendarCheck` "Refreshed daily", `LockKeyhole` "No personal data stored".
4. **Ask card** (the hero action): label "Ask a scheme fact", large input (56px), placeholder "e.g. What is the exit load for HDFC Mid Cap Fund?", primary button "Get the fact" with `ArrowRight`. Under the input: `ShieldAlert` micro-note "Please don't enter PAN, Aadhaar, account numbers, OTPs, email or phone."
5. **Fact-type chips** (scroll row): Expense ratio · Exit load · Min SIP · Lock-in · Riskometer · Benchmark · Statements. Clicking pre-fills "What is the [fact] of …" and focuses the input.
6. **Example questions:** title "Try one of these". 3 cards, each with fact icon + scheme tag + question text + `ArrowUpRight`.
7. **Answer panel** (appears after asking; replaces the empty state).
8. **Scheme strip:** "Schemes covered". 5 small cards: scheme short name, category tag, riskometer pill (from data), "View source" link.
9. **Footer:** disclaimer again, "Sources: HDFC Mutual Fund, AMFI, SEBI, and the provided Groww scheme pages", privacy promise, "Not affiliated with HDFC AMC or Groww."

## 8. Answer panel states
| State | Header | Accent | Body | Footer |
|---|---|---|---|---|
| **Fact** | `BadgeCheck` "Verified fact" + scheme tag + fact-type tag | `--ff-primary-soft` header band | ≤3 sentences, key number bolded | Source chip (`ExternalLink` + domain + page title) · `CalendarCheck` "Last updated from sources: 2026-12-10" |
| **Process** | `FileDown` "How to" | primary-soft | ≤3 sentences | Same |
| **Performance redirect** | `TrendingUp` "Performance lives in the factsheet" | sunrise-soft | "I don't share return figures or comparisons. The official factsheet has the latest performance data." | Factsheet link + date |
| **Refusal (advice)** | `Compass` "I can only share facts" | calm-soft full background (no coloured left stripe) | Polite refusal + 2 "You could ask:" chips | `GraduationCap` educational link (AMFI/SEBI) |
| **Out of scope scheme** | `Info` "Not covered yet" | calm-soft | Lists the 5 schemes as chips | — |
| **PII blocked** | `ShieldAlert` "Let's keep that private" | caution-soft | "It looks like your question includes personal details (like a PAN or phone number). Please remove them; I don't need them to answer." | — (inline under input, request never sent) |
| **Can't verify** | `SearchX` "Couldn't verify that" | surface | "I couldn't find a verified answer in my sources." | Best-match scheme page link |
| **Loading** | Skeleton lines + "Checking official sources…" with a slow pulse on `ShieldCheck` | — | — | — |
| **Error** | `CloudOff` "Something went wrong" | surface | "Please try again in a moment." | Retry button |

The citation is **always** a single visual chip, so users learn where to look.

## 9. Microcopy
- Welcome: "Hi, I'm FundFacts. I answer factual questions about 5 HDFC Direct Growth schemes, with the official source every time."
- Empty state: `Sprout` "Every good decision starts with the right facts. Pick an example or ask your own question."
- Button: "Get the fact" (not "Submit", not "Ask AI").
- Loading: "Checking official sources…"
- Refusal: warm and non-judgemental. Never "I cannot". Prefer "I can only share facts, not advice."
- Use "₹" and Indian number formats (₹1,00,000) where amounts appear.

## 10. Motion
- 150–200ms ease-out for hover/focus. Answer panel fades and rises 8px on appear (200ms).
- Respect `prefers-reduced-motion`.
- No confetti, no number count-ups (they feel like hype).

## 11. Accessibility
- All text 4.5:1 or better (tokens above are pre-checked; sunrise is decorative only).
- Visible focus ring: 3px `--ff-primary` at 35% alpha + 1px solid primary.
- Input has a real `<label>`; the answer region is `aria-live="polite"`.
- Icon-only buttons get `aria-label`. Decorative SVGs get `aria-hidden="true"`.
- Touch targets ≥ 44px.

## 12. Responsive
- ≥ 1024: hero text left, illustration right; examples in 3 columns; schemes in 5 columns.
- 640–1023: illustration shrinks under the text; examples 3 → 1 column stacked; schemes 2–3 columns.
- < 640: single column; fact chips scroll horizontally; the "Get the fact" button goes full-width under the input.
