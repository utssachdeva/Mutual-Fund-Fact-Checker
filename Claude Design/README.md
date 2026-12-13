# FundFacts — Cursor Build Kit

Everything Claude (in Cursor) needs to build or rebuild the **FundFacts** mutual-fund FAQ assistant: a facts-only RAG app for five HDFC Direct Growth schemes.

## What's in the kit

| File | Purpose | When Claude should read it |
|---|---|---|
| `.cursor/rules/fundfacts.mdc` | Always-on project rules (non-negotiables, stack, style) | Auto-loaded by Cursor every chat |
| `docs/01-PRD.md` | Product requirements, user stories, acceptance criteria | Before any feature work |
| `docs/02-DESIGN-SYSTEM.md` | Visual language, tokens, components, icons, copy | Before any UI work |
| `docs/03-ARCHITECTURE.md` | RAG pipeline, data model, API, folder structure | Before backend work |
| `docs/04-GUARDRAILS.md` | Intent routing, refusal templates, PII rules, answer validator | Before any answer-generation work |
| `docs/05-BUILD-PROMPTS.md` | 10 sequenced prompts to paste into Cursor, one per phase | You paste these, in order |
| `docs/06-EVAL-SET.md` | 36 test questions with expected behaviour | Phase 9 (testing) and every regression |
| `docs/07-README-TEMPLATE.md` | Skeleton for the final deliverable README | Phase 10 |
| `design/tokens.css` | Drop-in CSS variables for the design system | Phase 6 |

## How to use it

1. Copy this folder's contents into the root of your repo (keep the `.cursor/` folder; it's hidden on macOS/Linux).
2. Open Cursor → Chat (Agent mode) → pick a Claude model.
3. Paste **Prompt 0** from `docs/05-BUILD-PROMPTS.md`. If you already have code (you do), it audits your app against the docs first instead of starting from scratch.
4. Go phase by phase. Run the "Done when" check at the end of each prompt before moving on. Commit after each phase.
5. Use `docs/06-EVAL-SET.md` as your acceptance test.

## Tips for working with Claude in Cursor

- Reference docs explicitly with `@docs/02-DESIGN-SYSTEM.md` in your prompt. The rules file tells Claude to read them, but explicit beats implicit.
- One phase per chat. Long chats drift; start a new chat per phase and re-attach the relevant docs.
- If Claude "improves" a guardrail (adds advice, drops the citation, lets numbers through without a source), point it at `docs/04-GUARDRAILS.md` and say *"the guardrails doc wins"*.
- Keep the visual reference (the Design canvas mockups) open beside Cursor. Screenshot it and drop the image into the chat for Phase 6.

## Two issues spotted in the current build

1. **Broken icons.** Your screenshot shows the literal words `info` and `menu_book` where icons should be. The Material Symbols font isn't loading, so the ligature text shows instead. The kit switches to inline SVG icons (lucide), which can't fail this way.
2. **Source wording.** The current copy says "sourced from official Groww scheme pages". Groww is an aggregator, not an official source (the brief allows only AMC, AMFI and SEBI). The kit keeps the Groww URLs as the brief requires, labels them honestly as the *provided corpus*, and adds HDFC MF / AMFI / SEBI pages so the strongest citation is official wherever possible. See `docs/03-ARCHITECTURE.md` § Source policy.
