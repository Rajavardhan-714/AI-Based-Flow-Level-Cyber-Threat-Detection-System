---
phase: "17"
slug: "dashboard-triage-export-ui"
status: approved
shadcn_initialized: false
preset: none
created: "2026-12-08"
---

# Phase 17 — UI Design Contract

> Visual and interaction contract for **Dashboard Triage & Export UI** (`UI-01`, `UI-02`, `UI-03`), locked to `design/DESIGN.md` (Sentinel Mist & Plum v2.0) and existing `frontend/` Tailwind v3.4.17 tokens.

---

## Design System

| Property | Value |
|----------|-------|
| Tool | none (custom Tailwind CSS `~3.4.17` + `design/DESIGN.md` tokens) |
| Preset | not applicable (Sentinel Mist & Plum v2.0) |
| Component library | custom (`frontend/src/components/` — 10 v1.3 primitives; zero new `package.json` dependencies) |
| Icon library | `lucide-react` (`^0.460.0`) |
| Font | `Manrope` (`font-display`), `Geist` (`font-sans`), `Geist Mono` (`font-mono`) |

---

## Component Inventory

Enumerated from `frontend/src/components/` (`Get-ChildItem -Path "frontend\src"` — 10 primitives — `sentinel-frontend@1.3.0` — `2026-12-08`).

| Component | Import path | Notes |
|-----------|-------------|-------|
| `Button` | `../components` | Primary (`bg-accent`), secondary (`bg-surface`), and disabled states (`min-h-[44px]`) |
| `Card` | `../components` | Section/article surface (`bg-surface`, `border-hairline`) |
| `StatusChip` | `../components` | Semantic severity/state pill (`threat`, `suspicious`, `safe`) |
| `ActionRow` | `../components` | Action item with status/disclosure |
| `AlertSheet` | `../components` | Accessible modal/sheet (`useFocusTrap`) |
| `InfoPopover` | `../components` | Plain-language explanation popover |
| `TrafficTable` | `../components` | Flow list with provenance/sample markers |
| `StatusHero` | `../components` | Top-level network status banner (preserves v1.3 simulated-never-safe invariant) |

---

## Spacing Scale

Declared values (multiples of 4px, matching `design/DESIGN.md` and `frontend/tailwind.config.js`):

| Token | Value | Usage |
|-------|-------|-------|
| xs | 4px | Icon gaps, inline badge padding (`gap-1`, `py-1`) |
| sm | 8px | Compact element spacing (`gap-2`, `space-y-2`) |
| md | 16px | Default element spacing (`gap-4`, `p-4`, `space-y-4`) |
| lg | 24px | Section & card grid gaps (`gap-6`, `space-y-6`) |
| xl | 32px | Page/container padding (`p-8`) |
| 2xl | 48px | Major section breaks |
| 3xl | 64px | Page-level spacing |

Exceptions: `44px` minimum height/width on interactive controls (`min-h-[44px]`) for WCAG 2.x touch-target compliance.

---

## Typography

| Role | Size | Weight | Line Height |
|------|------|--------|-------------|
| Body (`body-md`) | 14px | 400 | 1.50 (21px) |
| Label (`label-md` / `label-sm`) | 13px / 12px | 500 / 600 | 1.38 (18px) / 1.33 (16px) |
| Heading (`headline-sm` / `headline-md`) | 18px / 24px | 700 / 800 | 1.44 (26px) / 1.25 (30px) |
| Display (`display`) | 44px (32px mobile) | 800 | 1.14 (50px) |

Data/counts/timestamps/flow IDs use `font-mono` (`Geist Mono`, 13px, weight 400).

---

## Color

| Role | Value | Usage |
|------|-------|-------|
| Dominant (60%) | `#EEF2F4` (`bg-background`) | Page background |
| Secondary (30%) | `#FFFFFF` (`bg-surface`), `#E4EAED` (`bg-surface-sunken`), `#1D2330` (`text-ink`), `#566074` (`text-ink-muted`) | Cards, nav, text, sample/demo badges |
| Accent (10%) | `#6E2E63` (`bg-accent`, `border-accent`, `text-accent`, `#F3E8F1` `bg-accent-soft`) | Enabled "Training export (CSV)" CTA, "Save verdict" CTA, active category/filter selection |
| Destructive / Threat | `#C4281C` / `#B3221A` (`bg-threat-fill`, `border-threat-stroke`, `text-threat-text`) | Threat status chips, API error banners |
| Safe / Confirmed | `#1F7A5A` / `#1A6B4E` (`bg-safe-fill`, `border-safe-stroke`, `text-safe-text`) | Confirmed Benign / labeled success pill |

Accent reserved for:
1. Enabled **Training export (CSV)** primary button on the Connect screen.
2. **Save verdict** submit button and selected category pill in the Alerts / Alert Detail triage control.
3. Existing active navigation/filter pills.

---

## Copywriting Contract

| Element | Copy |
|---------|------|
| Primary CTA (Export) | `Training export (CSV)` |
| Primary CTA (Triage) | `Save verdict` |
| Disabled Export Reason (0 eligible labels) | `No confirmed live labels yet. Triage at least one live alert before exporting training data.` |
| Disabled Export Reason (Demo / Replay active) | `Demo and replay traffic cannot be exported as training data. Switch to a live capture session with confirmed labels.` |
| Disabled Export Reason (Capture unavailable) | `Capture status unavailable. Connect to the Sentinel service to check export readiness.` |
| Export Error State | `Could not download training CSV: {detail}. Check that confirmed live labels exist and retry.` |
| Triage Success Badge | `Labeled: {category}` (with timestamp or `operator` provenance note) |
| Triage Error State | `Could not save verdict: {detail}. No changes were saved.` |
| Demo / Replay Row Badge | `demo · excluded from export` / `replay · excluded from export` (or existing `sample data` badge) |
| Empty Capture Counts | `0 captured · 0 labeled · 0 eligible for export` |
| Destructive confirmation | Not applicable (relabeling is non-destructive last-write-wins with timestamp audit). |

---

## UI Considerations

Applicable state considerations resolved: 5 covered, 0 backstop, 0 unresolved.

| Category | Element(s) | Status | Resolution / Reason |
|----------|------------|--------|---------------------|
| `empty` | Connect `Training export (CSV)` & capture stats card | ✅ covered | When `eligible_labeled === 0` (or `stats === null`), the `Training export (CSV)` button renders `disabled` with the documented plain-language reason below it and never triggers a download. |
| `demo-exclusion` | Connect export gate & Alerts / Alert Detail badges | ✅ covered | When Demo Mode or replay traffic is active (`isDemoMode` / `isReplaying` / `flow.isSample`), demo/replay items display a visible exclusion badge, `Training export (CSV)` cannot be enabled by demo labels, and `StatusHero` continues to obey the v1.3 "simulated must never claim safe" invariant. |
| `populated` | Connect capture status panel | ✅ covered | Displays `captured`, `labeled`, `unlabeled`, `eligible_labeled`, `excluded.demo` + `excluded.replay`, and all 8 `per_category` counts from `GET /capture/stats`. |
| `triage-submit` | Alerts inbox card & Alert Detail triage control | ✅ covered | Operator selects from the 8 canonical categories (`Benign` -> `label_binary: 0`; 7 attack categories -> `label_binary: 1`), optionally enters `operator_note`, and submits all `alert.flows.map(f => f.flow_id)` to `POST /capture/labels`, updating the alert's labeled state on 200 and refreshing capture stats. |
| `error` | Connect export & Alert triage submission | ✅ covered | Non-2xx responses (404/409/422/503/network failure) surface the truthful error message from the Copywriting Contract without falsely marking the alert as labeled or claiming success. |

---

## Verification & Quality Gates

- `npm --prefix frontend run typecheck` — zero TypeScript errors
- `npm --prefix frontend test` — all Vitest component/reducer/service tests pass
- `npm --prefix frontend run check:classes` — zero missing Tailwind token classes
- `npm --prefix frontend run build` — production Vite build succeeds with zero new `package.json` dependencies
