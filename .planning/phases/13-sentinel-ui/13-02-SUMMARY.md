# Phase 13-02 Summary — UI-02: Shared Component Library

**Phase:** 13-sentinel-ui / Plan 13-02
**Completed:** 2026-11-13
**Requirement:** UI-02 — 10 shared primitive components with Vitest tests, dev-only gallery, class coverage checker

---

## Deliverables Completed

### Token Additions (prerequisite to components)

**`frontend/src/index.css`** — added 3 explicit alpha tokens to `:root`:
- `--color-surface-tray: rgba(228, 234, 237, 0.50)` (table header / hover tint)
- `--color-surface-sheet: rgba(255, 255, 255, 0.95)` (modal / sheet background)
- `--color-threat-row-tint: rgba(253, 231, 228, 0.30)` (threat-row row highlight)

**`frontend/tailwind.config.js`** — added:
- Corresponding color tokens: `surface-tray`, `surface-sheet`, `threat-row-tint`
- Full `fontSize` scale: `display`, `display-mobile`, `headline-md`, `headline-sm`, `body-lg`, `body-md`, `label-md`, `label-sm`, `data`
- `boxShadow.card` already existed; no change needed

**Reason:** Tailwind cannot decompose `var(--color-X)` for opacity modifiers (`bg-surface-sunken/50`).
Explicit alpha tokens bypass this limitation. No existing token values were modified.

### `audit_contrast.js` — updated to 41 pairs

Added 4 new text-on-alpha pairs:
- `ink`/`threat-text` on `threat-row-tint` (4.5:1 min)
- `ink`/`ink-muted` on `surface-sheet` (4.5:1 min)

**Known design constraint (unchanged):** `chart-baseline on surface-sunken` = 2.55:1 (below 3:1).
Design rule added to audit output: _"charts must sit on surface (white) cards only."_

### `scripts/check_classes.mjs` — new

Extracts token-based Tailwind classes from `src/**/*.tsx`, verifies each is present in `dist/assets/*.css`.
Wired as `"check:classes"` in `package.json`. Runs after `npm run build`.

**Script design:**
- Uses `css.includes('.' + cssSelectorToken(cls))` with single-backslash escaping (matching Tailwind's minified output)
- Escapes: `.` → `\.`, `:` → `\:`, `[` → `\[`, `]` → `\]`, `/` → `\/`
- Template literal extraction strips `${expr}` and stray leading/trailing quotes

### `vitest.config.ts` — new

```ts
import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
export default defineConfig({ plugins: [react()], test: { environment: 'jsdom', globals: true } });
```

### `src/types/index.ts` — new

Exports: `Severity`, `HeroStatus`, `ButtonVariant`, `TrafficRowData`, `DataPoint`

### `src/utils/severitySort.ts` — new

`sortBySeverity(rows: TrafficRowData[]): TrafficRowData[]` — sorts Threat → Suspicious → Safe.
Test: `severitySort.test.ts` (3 tests).

### 10 Components in `src/components/`

| # | Component | Test File | Tests | Notes |
|---|-----------|-----------|-------|-------|
| 1 | `Button.tsx` | `Button.test.tsx` | 3 | 44px min-h; primary/secondary/destructive; loading+disabled with reason |
| 2 | `StatusChip.tsx` | `StatusChip.test.tsx` | 3 | ShieldCheck/TriangleAlert/OctagonAlert @1.5; solid Threat chip |
| 3 | `Card.tsx` | `Card.test.tsx` | 1 | Double-bezel shadow, no backdrop blur, `bg-surface-tray` padding |
| 4 | `StatusHero.tsx` | `StatusHero.test.tsx` | 3 | Exports `DISCONNECTED_HEADLINE`; safety invariant guard; `aria-live polite` |
| 5 | `Gauge.tsx` | `Gauge.test.tsx` | 3 | `valueMs: number \| null`; null→"—"; overSla text+icon via props |
| 6 | `ActionRow.tsx` | `ActionRow.test.tsx` | 2 | `buttonLabel` prop (not `buttonText`) |
| 7 | `InfoPopover.tsx` | `InfoPopover.test.tsx` | 2 | Portal via `createPortal`; one-at-a-time; Escape closes |
| 8 | `TrafficTable.tsx` | `TrafficTable.test.tsx` | 2 | `<button>` in `<th>`; aria-sort; View button per row |
| 9 | `AlertSheet.tsx` | `AlertSheet.test.tsx` | 3 | Escape+scrim close; focus trap; body scroll lock; closed → no DOM |
| 10 | `Chart.tsx` | `Chart.test.tsx` | 2 | xDomain/yDomain/xTicks/yTicks/formatX/formatY/endLabels; sr-only table |

**Total: 11 test files, 27 tests (including severitySort).**

### `src/components/index.ts` — barrel exports all 10 components

### `src/dev/Gallery.tsx` — dev-only gallery

All 10 components in all states. Loaded via `lazy()` dynamic import, gated by `import.meta.env.DEV`
and `?gallery` URL parameter. **Absent from production bundle** (Vite tree-shakes at build time).

### `src/vite-env.d.ts` — new

`/// <reference types="vite/client" />` — required for `import.meta.env` TypeScript support.

---

## Verification Results

| Check | Result | Detail |
|-------|--------|--------|
| `npm run typecheck` | ✅ Exit 0 | — |
| `npm test` | ✅ Exit 0 | 11 files, 27 tests, all pass |
| `npm run build` | ✅ Exit 0 | `dist/` generated, 142.84 kB JS (gzip 45.95 kB) |
| `npm run check:classes` | ✅ Exit 0 | 123 token classes verified present |
| `npm run audit:contrast` | ✅ Exit 0 | 41 pairs: 40 pass/exempt, 1 design constraint |
| Gallery in `dist/` | ✅ Absent | Tree-shaken by Vite production build |
| `git status --short` | ✅ Read-only | No commits made |

---

## Deviations from Plan

### 1. Breakpoint prefix corrections (component bug)

**Found:** 5 components used `sm:`, `md:` Tailwind breakpoint prefixes, which are **not configured** in
`tailwind.config.js`. The project uses custom screens: `mobile`, `tablet`, `desktop`, `wide`.

**Fixed in:**
- `ActionRow.tsx`: `sm:flex-row sm:items-center` → `tablet:flex-row tablet:items-center`
- `InfoPopover.tsx`: `sm:w-80` → `tablet:w-80`
- `StatusHero.tsx`: `sm:p-8 md:flex-row md:items-center sm:text-headline-md` → `tablet:p-8 tablet:flex-row tablet:items-center tablet:text-headline-md`
- `TrafficTable.tsx`: `rounded-DEFAULT` → `rounded`

**Root cause:** `rounded-DEFAULT` and `sm:`/`md:` prefixes were carried from initial Tailwind muscle memory.
`rounded-DEFAULT` is not a valid utility — Tailwind generates `.rounded` from the `DEFAULT` key.
`sm:` and `md:` are absent from the custom screens config.

**Impact:** No behavior change — components still respond to the `tablet` (768px) breakpoint as intended.

### 2. `check_classes.mjs` escaping rewrite

The original script's regex did not escape `.`, `:`, `[`, `]` for CSS selector comparison.
Tailwind minified CSS uses single-backslash escaping (`py-3\.5`, `hover\:bg-accent`).
The script was rewritten to use `css.includes()` with a `cssSelectorToken()` escape helper
instead of a regex, eliminating all false positives.

Additionally, template literal extraction was fixed to strip stray leading/trailing quotes produced
by ternary expressions inside template strings.

### 3. `rounded-DEFAULT` invalid in Button, AlertSheet, InfoPopover

Discovered via `check:classes` — `rounded-DEFAULT` is not a valid Tailwind utility class.
Replaced with `rounded` throughout all 5 affected files.

### 4. Opacity modifier limitation (confirmed from 13-01)

`bg-surface-sunken/50` and similar do NOT work with CSS variable color definitions.
Workaround: replaced with explicit alpha tokens (`surface-tray`, `surface-sheet`, `threat-row-tint`).
This is documented as a known constraint.

---

## Known Design Constraint (unchanged from 13-01)

`chart-baseline on surface-sunken`: 2.55:1 — below the 3:1 graphical threshold.
**No design token modified.** Audit reports it as `DESIGN⚠` and prints:
> "charts must sit on surface (white) cards only."

---

## Tailwind Config Breakpoints Reference

For 13-03 and beyond — always use these breakpoint prefixes (never `sm:`/`md:`/`lg:`):

| Tailwind prefix | Breakpoint |
|----------------|------------|
| `mobile:` | 375px |
| `tablet:` | 768px |
| `desktop:` | 1280px |
| `wide:` | 1440px |

