---
name: "FundFacts Design System"
description: "Calm, institutional Indian retail-finance FAQ design system built around deep forest teal, warm off-white paper surfaces, and high-legibility editorial typography."
---

## Overview

FundFacts is a facts-only Mutual Fund FAQ Assistant for five HDFC Direct Growth schemes. The visual system evokes a trustworthy Indian retail-finance reference desk—calm, institutional, and airy—never a trading terminal or a promotional fintech chatbot.

The design pairs warm off-white paper surfaces with deep forest-teal ink, generous reading margins, and clear typographic hierarchy. Distinct, restrained semantic surface treatments separate verified factual answers, polite advisory refusals, and factsheet redirects so users never confuse a refusal or redirect with a verified scheme fact.

## Colors

The palette anchors on deep forest teal (`#00342F` / `#0F4C45`) for primary actions, brand ink, and verified citation links, resting on warm off-white paper (`#FAF8F3`) and crisp white card surfaces (`#FFFFFF`).

- **Primary:** Deep forest teal for primary CTAs, citation links, and active focus states.
- **Secondary:** Muted sage-slate for subtle allowlist pills, borders, and secondary metadata.
- **Tertiary:** Warm terracotta-umber for polite advisory refusals, keeping them clearly distinct from verified facts without looking like a harsh system crash.
- **Semantic State Surfaces:** Dedicated surface and ink pairs for Factual Answers (cool forest-tinted paper), Refusals (warm umber-tinted paper), Factsheet Redirects (slate-blue institutional paper), and the persistent Disclaimer bar (warm archival paper).

```yaml
colors:
  paper-bg: "#FAF8F3"
  disclaimer-surface: "#EFECE4"
  on-disclaimer-surface: "#2C2E2C"
  fact-surface: "#F2F7F5"
  on-fact-surface: "#0F3D37"
  fact-border: "#B5CBC6"
  refusal-surface: "#FDF3F0"
  on-refusal-surface: "#5C2B1C"
  refusal-border: "#DC9C86"
  redirect-surface: "#F2F5F9"
  on-redirect-surface: "#1E3A5F"
  redirect-border: "#B8C7D9"
  light:
    primary: "#00342F"
    on-primary: "#FFFFFF"
    primary-container: "#0F4C45"
    on-primary-container: "#84BBB2"
    secondary: "#4E625F"
    on-secondary: "#FFFFFF"
    secondary-container: "#CEE4DF"
    on-secondary-container: "#526763"
    tertiary: "#4A2212"
    on-tertiary: "#FFFFFF"
    tertiary-container: "#653726"
    on-tertiary-container: "#E2A18A"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
    error-container: "#FFDAD6"
    on-error-container: "#93000A"
    background: "#F8FAF8"
    on-background: "#191C1B"
    surface: "#F8FAF8"
    surface-dim: "#D9DAD9"
    surface-bright: "#F8FAF8"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F3F4F2"
    surface-container: "#EDEEEC"
    surface-container-high: "#E7E8E7"
    surface-container-highest: "#E1E3E1"
    on-surface: "#191C1B"
    surface-variant: "#DBE4E1"
    on-surface-variant: "#404947"
    outline: "#707977"
    outline-variant: "#BFC8C6"
    inverse-surface: "#2E3130"
    inverse-on-surface: "#F0F1EF"
    inverse-primary: "#99D1C8"
    shadow: "#000000"
    scrim: "#000000"
  dark:
    primary: "#99D1C8"
    on-primary: "#003732"
    primary-container: "#0F4C45"
    on-primary-container: "#84BBB2"
    secondary: "#B5CBC6"
    on-secondary: "#203431"
    secondary-container: "#374B47"
    on-secondary-container: "#A4BAB5"
    tertiary: "#FAB79F"
    on-tertiary: "#4E2515"
    tertiary-container: "#653726"
    on-tertiary-container: "#E2A18A"
    error: "#FFB4AB"
    on-error: "#690005"
    error-container: "#93000A"
    on-error-container: "#FFDAD6"
    background: "#111413"
    on-background: "#E1E3E1"
    surface: "#111413"
    surface-dim: "#111413"
    surface-bright: "#373A39"
    surface-container-lowest: "#0C0F0E"
    surface-container-low: "#191C1B"
    surface-container: "#1D201F"
    surface-container-high: "#282B2A"
    surface-container-highest: "#323534"
    on-surface: "#E1E3E1"
    surface-variant: "#404947"
    on-surface-variant: "#BFC8C6"
    outline: "#899390"
    outline-variant: "#404947"
    inverse-surface: "#E1E3E1"
    inverse-on-surface: "#2E3130"
    inverse-primary: "#306760"
    shadow: "#000000"
    scrim: "#000000"
```

## Typography

Typography pairs **Gelasio** (a crisp transitional serif) for the FundFacts brand mark and primary page titles with **PT Sans** (a clean, open humanist sans-serif) for queries, factual answers, example chips, and disclaimers, and **Red Hat Mono** for dates, scheme codes, and tabular figures.

```yaml
typography:
  display-lg:
    fontFamily: "Gelasio"
    fontSize: 40px
    fontWeight: 600
    lineHeight: 48px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Gelasio"
    fontSize: 30px
    fontWeight: 600
    lineHeight: 36px
    letterSpacing: -0.25px
  headline-lg:
    fontFamily: "Gelasio"
    fontSize: 26px
    fontWeight: 600
    lineHeight: 34px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "PT Sans"
    fontSize: 20px
    fontWeight: 700
    lineHeight: 28px
    letterSpacing: 0px
  title-md:
    fontFamily: "PT Sans"
    fontSize: 16px
    fontWeight: 700
    lineHeight: 24px
    letterSpacing: 0px
  body-lg:
    fontFamily: "PT Sans"
    fontSize: 17px
    fontWeight: 400
    lineHeight: 26px
    letterSpacing: 0px
  body-md:
    fontFamily: "PT Sans"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 23px
    letterSpacing: 0px
  body-sm:
    fontFamily: "PT Sans"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0.1px
  label-lg:
    fontFamily: "PT Sans"
    fontSize: 14px
    fontWeight: 700
    lineHeight: 20px
    letterSpacing: 0.1px
  label-md:
    fontFamily: "PT Sans"
    fontSize: 13px
    fontWeight: 700
    lineHeight: 18px
    letterSpacing: 0.15px
  label-sm:
    fontFamily: "PT Sans"
    fontSize: 12px
    fontWeight: 700
    lineHeight: 16px
    letterSpacing: 0.2px
  mono-sm:
    fontFamily: "Red Hat Mono"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
```

## Layout & Spacing

Desktop uses a centered narrow reading column (`max-w-2xl`, ~680px) over the warm paper atmosphere with generous whitespace and a persistent sticky disclaimer bar at the top. Mobile (`390px`) stacks all elements in a single full-width column with thumb-friendly input and full-width tappable citation links.

A strict 4px/8px spacing scale governs internal component padding and vertical rhythm.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 40px
  page-margin: 20px
```

## Elevation & Depth

FundFacts uses **Low-contrast outlines and subtle tonal layering** rather than heavy drop shadows. The main composition floats directly on the warm paper atmosphere without wrapping the hero in a card. Only interactive containers (example chips, query composer, and the active answer panel) use crisp `1px` borders and `surface-container-lowest` (`#FFFFFF`) or semantic state fills.

## Shapes

Corners are restrained and architectural—never bubbly. Answer cards and the query composer use `12px` (`md`), buttons and interactive chips use `8px` (`DEFAULT`), and status badges use `6px` (`sm`).

```yaml
rounded:
  sm: 6px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  full: 9999px
```

## Motion & Micro-interaction

Motion is quiet and immediate. Focus rings, hover states on example chips, and button transitions resolve in `120ms` (`ease-out`). Answer panels enter with a subtle opacity/translate settle (`200ms`). No decorative loops, pulsing dots, or bouncy animations.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 200ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
```

## Voice & Content Strategy

- **Tone:** Clear, calm, institutional, and concise. Never salesy, never "AI-powered wealth coach." Prefer phrases like "Verified scheme facts from curated public sources."
- **Capitalisation:** Sentence case for headings, buttons, example chips, and disclaimers. Exact official scheme names preserved (e.g. `HDFC Large Cap Fund – Direct Growth`).
- **Disclaimers & Privacy:** Persistent disclaimer ("Facts-only. No investment advice.") always visible. Privacy microcopy near the input reminds users not to paste PAN, Aadhaar, account numbers, OTPs, email, or phone.
- **Dates & Numbers:** ISO dates (`YYYY-MM-DD`) in `mono-sm` for source timestamps; `tabular-nums` for all percentages and rupee amounts.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Banner** → `@components/banner.html` — `banner-info`, `banner-with-action`, `banner-dismissible`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
