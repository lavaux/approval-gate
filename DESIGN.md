---
name: approval-gate
description: A quiet local console where only a waiting request is loud, and only as loud as its risk.
colors:
  bg: "oklch(97.4% 0.005 255)"
  surface: "oklch(100% 0 0)"
  surface-2: "oklch(95.6% 0.007 255)"
  ink: "oklch(23% 0.018 260)"
  muted: "oklch(47% 0.016 260)"
  line: "oklch(89% 0.009 260)"
  line-strong: "oklch(78% 0.012 260)"
  focus: "oklch(55% 0.17 255)"
  on-ink: "oklch(99% 0 0)"
  risk-low-solid: "oklch(52% 0.15 185)"
  risk-low-ink: "oklch(44% 0.13 185)"
  risk-low-tint: "oklch(96.5% 0.032 185)"
  risk-low-line: "oklch(80% 0.085 185)"
  risk-medium-solid: "oklch(52% 0.15 76)"
  risk-medium-ink: "oklch(44% 0.13 76)"
  risk-medium-tint: "oklch(96.5% 0.032 76)"
  risk-medium-line: "oklch(80% 0.085 76)"
  risk-high-solid: "oklch(52% 0.15 18)"
  risk-high-ink: "oklch(44% 0.13 18)"
  risk-high-tint: "oklch(96.5% 0.032 18)"
  risk-high-line: "oklch(80% 0.085 18)"
  status-connected: "oklch(62% 0.14 160)"
  status-lost: "oklch(62% 0.17 30)"
typography:
  headline:
    fontFamily: "system-ui, -apple-system, Segoe UI, Cantarell, Ubuntu, Noto Sans, sans-serif"
    fontSize: "1.05rem"
    fontWeight: 650
  title:
    fontFamily: "system-ui, -apple-system, Segoe UI, Cantarell, Ubuntu, Noto Sans, sans-serif"
    fontSize: "1rem"
    fontWeight: 650
  reason:
    fontFamily: "system-ui, -apple-system, Segoe UI, Cantarell, Ubuntu, Noto Sans, sans-serif"
    fontSize: "1.02rem"
    fontWeight: 600
    lineHeight: 1.5
  body:
    fontFamily: "system-ui, -apple-system, Segoe UI, Cantarell, Ubuntu, Noto Sans, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: "tnum"
  label:
    fontFamily: "system-ui, -apple-system, Segoe UI, Cantarell, Ubuntu, Noto Sans, sans-serif"
    fontSize: "0.85rem"
    fontWeight: 400
  label-strong:
    fontFamily: "system-ui, -apple-system, Segoe UI, Cantarell, Ubuntu, Noto Sans, sans-serif"
    fontSize: "0.82rem"
    fontWeight: 650
  caption:
    fontFamily: "system-ui, -apple-system, Segoe UI, Cantarell, Ubuntu, Noto Sans, sans-serif"
    fontSize: "0.78rem"
    fontWeight: 600
  mono:
    fontFamily: "ui-monospace, SFMono-Regular, DejaVu Sans Mono, Menlo, monospace"
    fontSize: "0.84rem"
    lineHeight: 1.5
  kbd:
    fontFamily: "ui-monospace, SFMono-Regular, DejaVu Sans Mono, Menlo, monospace"
    fontSize: "0.72rem"
    fontWeight: 600
    lineHeight: 1
rounded:
  kbd: "4px"
  chip-sm: "5px"
  chip: "7px"
  control: "8px"
  panel: "10px"
  pill: "999px"
spacing:
  inline-tight: "0.35rem"
  inline: "0.45rem"
  control-y: "0.45rem"
  control-x: "0.8rem"
  card: "1rem"
  page: "1.25rem"
  section: "2.25rem"
  column: "64rem"
components:
  button-once:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.on-ink}"
    rounded: "{rounded.control}"
    padding: "0.45rem 0.8rem"
    height: "2.3rem"
  button-once-hover:
    backgroundColor: "color-mix(in oklch, var(--ink) 86%, var(--bg))"
  button-lasting:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0.45rem 0.8rem"
    height: "2.3rem"
  button-lasting-hover:
    backgroundColor: "{colors.surface-2}"
  button-deny:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0.45rem 0.8rem"
    height: "2.3rem"
  button-quiet:
    backgroundColor: "transparent"
    textColor: "{colors.muted}"
    rounded: "{rounded.control}"
    padding: "0.45rem 0.8rem"
  button-quiet-hover:
    backgroundColor: "{colors.surface-2}"
    textColor: "{colors.ink}"
  request-card:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.panel}"
  request-head:
    backgroundColor: "{colors.risk-medium-tint}"
    padding: "0.65rem 1rem"
  request-body:
    padding: "0.9rem 1rem 1rem"
  service-chip:
    backgroundColor: "{colors.risk-medium-solid}"
    textColor: "{colors.on-ink}"
    rounded: "{rounded.chip}"
    size: "1.9rem"
  service-chip-sm:
    rounded: "{rounded.chip-sm}"
    size: "1.45rem"
  risk-badge:
    textColor: "{colors.risk-medium-ink}"
    typography: "{typography.label-strong}"
  preview:
    backgroundColor: "{colors.surface-2}"
    rounded: "{rounded.control}"
    typography: "{typography.mono}"
  tag:
    textColor: "{colors.muted}"
    rounded: "{rounded.pill}"
    padding: "0.05rem 0.5rem"
    typography: "{typography.caption}"
  kbd:
    textColor: "{colors.muted}"
    rounded: "{rounded.kbd}"
    padding: "0.18rem 0.35rem"
    typography: "{typography.kbd}"
  segmented-on:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.on-ink}"
  ledger-head:
    backgroundColor: "{colors.surface-2}"
    textColor: "{colors.muted}"
    typography: "{typography.caption}"
---

# Design System: approval-gate

## Overview

**Creative North Star: "The Quiet Console"**

A single pinned tab that sits beside a terminal all day and says nothing until an agent asks for something. Everything at rest is cool, low-chroma neutral: near-white panels on a faintly blue-grey ground, hairline borders, one system sans. The only saturated colour on the page belongs to a request, and how much colour it gets scales with its risk: a teal shield is a tint and a thin border, a red octagon is a tinted band, a 2px solid border and a two-press approval.

Colour is a hint, never the message. Every risk is also a shape (shield, triangle, filled octagon) and a word, every service also prints its name next to its chip, and every ledger outcome is an icon and a word with no hue at all. The decision controls stay out of the risk palette entirely, so a red card never makes its Approve button look like a warning, and a teal card never makes it look like a go-ahead.

The page refuses the generic admin look: no blue-filled cards, no brand-coloured primary buttons, no dashboard tiles. It is dense, tabular-numbered and keyboard-first, closer to a terminal's calm than to a SaaS panel.

**Key Characteristics:**
- Cool OKLCH neutrals (hue 255 to 260, chroma 0.005 to 0.018) with light and dark schemes that swap token values only.
- Three risk bands (teal 185, amber 76, red 18); each service takes one of four hue steps and one of three lightness steps inside its band.
- Risk carried three ways: hue, icon shape, word.
- Decisions in ink, not risk colour: solid ink for once, outline plus TTL tag for lasting grants, neutral outline with an X for deny.
- One inline SVG sprite on a 24px grid, 1.8 stroke, round caps and joins.

## Colors

Restrained cool neutrals carry the page; three risk hues are spent only on requests, grants and ledger service cells.

### Primary
- **Console Ink** (oklch(23% 0.018 260)): text, the once-scope button fill, the pressed segment, the armed outline. It is the page's only "primary" colour.
- **Focus Blue** (oklch(55% 0.17 255)): focus rings, the selected-card outline, `accent-color` and selection tint. Never a fill.

### Risk bands
Every risk-coloured element sets `--h` (a hue inside its band) and optionally `--dl` (lightness step), then derives four roles from shared lightness and chroma: **solid** (L 52%, C 0.15, plus `--dl` times `--dl-dir`; chip fill and high-risk border), **ink** (L 44%, C 0.13; risk badge text, warning line, countdown under 20 s), **tint** (L 96.5%, C 0.032; card header band) and **line** (L 80%, C 0.085; card border and head divider). The frontmatter records each band at its centre hue.
- **Shallows Teal** (hue 185, spread ±24): low risk, shield-with-check icon.
- **Signal Amber** (hue 76, spread ±16): medium risk, triangle icon; also the default when a level is unknown.
- **Ember Red** (hue 18, spread ±12): high risk, filled octagon icon.

`tone()` hashes the service name (FNV-1a) to pick hue `centre + spread * (k*2/3 - 1)` for k in 0..3, and a lightness step of 0, 6 or 12 points applied to solid only, in the direction `--dl-dir` gives: darker in light mode, lighter in dark mode, so the chip letter keeps at least 5:1 contrast. A service keeps its colour across visits; two services in the same band rarely collide.

### Neutral
- **Mist Ground** (oklch(97.4% 0.005 255)): page background; the sticky header is this at 92% with an 8px backdrop blur.
- **Paper** (oklch(100% 0 0)): cards, rows, ledger table, outline buttons.
- **Paper Recess** (oklch(95.6% 0.007 255)): preview well, ledger header, hover fill.
- **Slate Muted** (oklch(47% 0.016 260)): secondary text, counts, timers, kbd hints, lapsed outcomes.
- **Hairline** (oklch(89% 0.009 260)) and **Hairline Strong** (oklch(78% 0.012 260)): dividers; control and kbd borders.
- **Status Green / Status Red** (oklch(62% 0.14 160), oklch(62% 0.17 30)): the 0.55rem connection dot only, always next to its word.

### Named Rules
**The Earned Colour Rule.** Saturated colour appears only on something that carries a risk level: a pending card, a grant row, a ledger service cell, the favicon dot. Chrome, headings and controls stay neutral.

**The Never Hue Alone Rule.** Risk is hue plus icon plus word; outcome is icon plus word; service colour sits next to the printed name. Remove all colour and every state must still read.

**The Ink Decides Rule.** Approve and deny never take a risk hue. Once is solid ink, lasting is an outline with a TTL tag, deny is a neutral outline with an X.

## Typography

**Sans:** `system-ui, -apple-system, "Segoe UI", Cantarell, Ubuntu, "Noto Sans", sans-serif`, so the page reads as part of the desktop next to the terminal. No web fonts (the CSP forbids them).
**Mono:** `ui-monospace, "SFMono-Regular", "DejaVu Sans Mono", Menlo, monospace`, used only for keys, resources, grant keys, preview text and kbd hints, at .86em inline.

Body runs at 15px/1.5 with tabular numerals everywhere so countdowns and timestamps do not jitter.

### Hierarchy
- **Reason** (600, 1.02rem, 1.5): the agent's stated reason, the first thing read on a card; pre-wrapped.
- **Headline** (650, 1.05rem): section heads, each led by its icon ("Waiting for you", "Active grants", "Ledger").
- **Title** (650, 1rem): the "Approval gate" brand in the header.
- **Body** (400, 15px, 1.5): service name (650 bold), action, preview title (600), notes.
- **Label** (400, 0.85rem): status, countdown, segmented filters, select; resource line at 0.88rem.
- **Label Strong** (650, 0.82rem): risk badge.
- **Caption** (600, 0.78rem): ledger column heads and tags (tags at 400).
- **Mono** (0.84rem, 1.5): preview body, capped at 24rem tall (12rem on low risk).
- **Kbd** (600, 0.72rem, 1): key hints with a 2px bottom border.

## Layout

One centred column (max 64rem) with 1.25rem side padding (1rem under 44rem). Sections stack in a fixed order, pending, grants, ledger, separated by 2.25rem. Cards stack with 1rem gaps; inside them inline gaps are small (0.35 to 0.6rem) and content is padded 1rem horizontally. The pending card scrolls into view with a 5rem top margin to clear the sticky header.

Under 44rem: the ledger table collapses to a two-column grid per row with the detail spanning full width, action buttons go full width, key hints and the notification label hide, filters wrap onto their own line, and the segmented control scrolls sideways.

## Elevation & Depth

Mostly flat with tonal layering (ground, paper, recess). One shadow exists, and only pending request cards carry it, so a waiting request is the one thing lifted off the page.

**Shadow Vocabulary**
- **Card lift** (`0 1px 2px oklch(0% 0 0 / .05), 0 4px 14px -6px oklch(0% 0 0 / .08)`): pending request cards only.
- The sticky header uses translucency and `backdrop-filter: blur(8px)`, not a shadow.

**The Only Lifted Thing Rule.** Grants, ledger, notices and the idle state sit flat on hairline borders; nothing but a pending request casts a shadow.

## Shapes

Gently rounded rectangles in a tight family: 10px for panels (cards, grant rows, ledger, idle box, notice), 8px for controls and wells (buttons, preview, segmented control, select), 7px and 5px for service chips, 4px for kbd, and full pills for tags. Borders are 1px hairlines; a high-risk card's border thickens to 2px in its solid hue. The idle state uses a dashed Hairline Strong border, the only dashed line on the page.

Icons come from one inline sprite: 24px grid, 1.15em size, 1.8 stroke, round caps and joins, `currentColor`. The high-risk octagon is the only filled icon (20% fill opacity) and its mark uses a 2.2 stroke.

## Components

### Decision buttons
Quiet ink controls whose weight follows safety, not risk. All are 2.3rem tall, 8px radius, 0.45rem by 0.8rem padding, icon then label then kbd hint.
- **Once** (`button-once`): solid ink, on-ink text, once icon (ring with dot), hover mixes ink 86% toward the ground. The most prominent choice because it is the safest.
- **Lasting** (`button-lasting`): Paper with Hairline Strong outline, timer icon, a pill TTL tag ("1 h"), hover fills Paper Recess. Its grant key is printed below the actions in mono ("2: later requests matching `key` pass without asking for 1 h").
- **Deny** (`button-deny`): the same neutral outline with an X icon and the D hint, pushed to the right end of the row.
- **Armed** (high risk only): first press swaps the icon to the octagon, relabels to "Press N again: ...", and adds a 2px ink outline at 3px offset; Esc or 4 s disarms.
- **Quiet** (`button-quiet`): transparent, muted text, used for Revoke, Show more and Enable notifications.
- States: `:focus-visible` 2px Focus Blue outline at 2px offset; `:active` nudges down 1px; disabled 45% opacity.

### Request card (signature component)
The one loud object. Paper body, 10px radius, 1px border in the band's line colour (2px solid for high), card lift shadow. The header band is the tint colour with a line divider and holds service chip, bold service name, muted action, risk badge and countdown. The body orders reason, resource (doc icon and mono), preview well, actions, grant note, key hints. High-risk cards add an ink-coloured warning line with the octagon. The selected card gets a 2px Focus Blue outline at 3px offset. New cards arrive with a 0.28s rise (`cubic-bezier(.16, 1, .3, 1)`), skipped under reduced motion.

### Service chip
A square monogram of the service's first letter (uppercase, 700) on the service's solid tone: 1.9rem at 7px radius in card headers, 1.45rem at 5px in grant rows and ledger cells. White text in light scheme, near-black (oklch(16% 0.01 260)) in dark. Decorative (`aria-hidden`), always beside the printed name.

### Risk badge
Icon plus word ("Low risk", "Medium risk", "High risk") in the band's ink colour, 0.82rem at 650. In the ledger it shrinks to 0.78rem at 500 with the bare level word.

### Countdown
Clock icon (timer icon in grant rows) and muted time. Under 20 seconds on a pending card it turns the band's ink colour at 600.

### Grant row
A grid row inside a 10px Paper panel with hairline dividers: small chip, bold service and mono key, timer countdown, quiet Revoke.

### Ledger
A Paper table with a Paper Recess header row (muted 0.78rem 600 column heads) and hairline row dividers. Columns: time (muted), outcome (icon plus word, no hue: approved, denied and revoked in ink at 600; timed out and cancelled in muted at 500), service (small chip, name, risk icon and word), request (bold action, mono resource, pill tags such as "by grant", "scope ...", "grant not stored", then the reason in muted 0.82rem). Filtered by a segmented control (pressed segment solid ink) and a service select.

### Tag and kbd
Tags are muted 0.78rem pills with a hairline border. Kbd hints are mono 600 0.72rem with a Hairline Strong border thickened to 2px at the bottom; on the ink button the kbd inherits on-ink with a 45% on-ink border.

### Idle and notice
Idle is a dashed 10px box with the inbox icon, "Nothing waiting." in ink 600 and a muted line. The notice is a Paper bar with a warm red hairline border (oklch(70% 0.12 30)) and the triangle icon, used for connection and token errors only.

## Do's and Don'ts

### Do:
- **Do** derive every risk colour from `--h` and the shared `--r-*-l` and `--r-*-c` tokens through the `.tone` class; never write a literal risk oklch on a component.
- **Do** pair every risk hue with its icon (shield, triangle, filled octagon) and its word.
- **Do** keep approve and deny in ink: solid ink for once, outline plus TTL tag for lasting, neutral outline with an X for deny.
- **Do** print a lasting scope's grant key and duration on the card, in mono.
- **Do** give every decision a key hint (1 to 9, D) and keep J/K and Esc working.
- **Do** use mono only for keys, resources, preview text and kbd hints.
- **Do** keep the card lift shadow for pending request cards alone.

### Don't:
- **Don't** colour an outcome, a button, a heading or the header with a risk hue.
- **Don't** show any state by hue alone, including the connection dot (it always sits next to its word).
- **Don't** add web fonts, a CDN, raster icons or icon fonts; new icons join the inline sprite on the 24px, 1.8-stroke grid.
- **Don't** use blue-filled cards or a brand-coloured primary button; Focus Blue is for focus and selection only.
- **Don't** add a second shadow or lift grants, ledger or notices off the page.
