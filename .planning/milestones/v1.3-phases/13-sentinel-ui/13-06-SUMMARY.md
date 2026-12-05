# Phase 13-06 Summary: Visual Regression Audit & Production Build Verification

**Milestone:** 13 — Sentinel UI
**Phase:** 13-06 — Visual Regression Pixel Diff Audit & Production Build Verification
**Execution Date:** 2026-12-05
**Git Branch:** `ui/phase-13`

---

## 1. What Was Built Per Task

### Task 13-06-01: Zero-Dependency PNG Codec & Capture Harness
- **Files:** `frontend/scripts/lib/png.mjs`, `frontend/scripts/visual_harness.html` (temporary, deleted before gates)
- **Deliverables:**
  - A hand-written PNG codec (`decodePNG`/`encodePNG`) built on Node's `zlib` and a local CRC32. It handles 8-bit, non-interlaced colour types 0/2/4/6 and rejects palette/interlaced input loudly.
  - Image helpers: `resizeBox` (area-average), `crop`, `contentBoundingBox` (isolates a centred phone mock on a flat canvas), and `dominantColors` (4-bit quantised palette).
  - A same-origin iframe capture harness that renders the built app at a fixed width regardless of the browser window, enables Demo Mode by clicking the native control, re-fits the iframe height via `window.__fit()`, and signals `HARNESS_READY` once settled.

### Task 13-06-02: Capture 1440px and 375px Screens
- **Files:** `design/visual-audit/captured/*.png` (10 captures), `frontend/src/components/AppShell.tsx`
- **Deliverables:**
  - Desktop captures at 1440px for `/monitor`, `/alerts`, `/alerts/TR-4089`, `/health`, `/connect` (Demo Mode on, scrolled to top).
  - Mobile captures at 375px for `/monitor` and `/alerts/TR-4089`.
  - Added `min-w-0` to the AppShell `<main>`: the 1440px viewport previously reported `scrollWidth = 1536` (the flex child could not shrink below its 1312px min-content); it now reports ~1457.

### Task 13-06-03: Pixel-Diff Audit Script & Structured Report
- **Files:** `frontend/scripts/visual_audit.mjs`, `frontend/package.json`, `design/visual-audit/visual-audit.json`, `design/visual-audit/diff/*.png` (7 heatmaps), `design/VISUAL-AUDIT.md`
- **Deliverables:**
  - `npm run audit:visual` maps each Stitch reference to its capture, normalises both to a common 480px width, and computes mean absolute difference, % differing pixels, a 3×3 region map, height ratio, and dominant palettes.
  - Mobile references are cropped to their phone content box; over-wide captures are cropped to the target viewport.
  - Writes red/white diff heatmaps, a JSON source of truth, and supports `--check` to fail on a missing/blank capture.
  - A structured Markdown report that **names** the differences per screen rather than claiming a match.

### Task 13-06-04: UI-07 Confirmation, Full Verification & Progress Tracking
- Confirmed `npm run copy:benchmarks` copies exactly the five approved JSON files, byte-identical (SHA-256 verified); confirmed `thresholds.ts` reads `suspicious_lower_bound` and `decision_threshold` from `threshold_calibration.json`.
- Deleted the temporary harness from both `scripts/` and `dist/`.
- Checked UI-06 and UI-07 in `REQUIREMENTS.md`; advanced `ROADMAP.md` / `STATE.md` to 6/6; wrote this summary.

---

## 2. Deviations from Original Plan

1. **Small layout fix instead of audit-only.** The working decision was to *document* the 1440px horizontal overflow rather than fix it. The audit confirmed the cause was a one-class flex-shrink defect (`<main>` min-content), so `min-w-0` was applied — a low-risk change that does not touch any design token. The finding and fix are both recorded in `design/VISUAL-AUDIT.md`.
2. **Harness iframe re-fitting.** Late async content (benchmarks, demo data) and the sidebar's `min-h-screen` made the iframe height unstable during first captures. The harness was changed to re-measure via `window.__fit()` and force `scrollTo(0,0)` immediately before each screenshot; a single fit is used because an iterative fit overshot on short pages.
3. **Mobile capture width.** Full-page screenshots are wider than 375px because the browser viewport exceeds the target. The audit crops captures to their viewport width before comparison, so the extra margin does not pollute the metric.
4. **No new unit tests.** 13-06 adds a gate script and report, not runtime behaviour; the existing 196 tests remain green. The audit is itself the regression gate (`audit:visual --check`).

---

## 3. Requirement Amendments Applied

1. **UI-06 (visual regression):** automated pixel diff at 1440px and 375px against every applicable Stitch reference; named differences per screen documented; no match asserted.
2. **UI-07 (build/package/thresholds):** five-file benchmark copy is byte-identical; thresholds read dynamically from `threshold_calibration.json`; production build succeeds with zero backend leak.
3. **Zero new dependencies:** `git diff frontend/package.json` shows only the added `audit:visual` script line.
4. **Safety invariants preserved:** approved breakpoints only; no looping motion; frozen `feature_aligner.py` / `transfer_trainer.py` untouched.

---

## 4. Verification Results

- **TypeScript Typecheck:** `tsc -b --noEmit` exited 0.
- **Unit & Integration Tests:** 196 tests across 26 files passing.
- **Production Bundle Build:** Succeeded (1614 modules).
- **Tailwind Class Audit:** 41 source files, 163 token classes, 0 missing/uncompiled; all variant prefixes allow-listed.
- **Build Asset Leak Check:** PASS — 0 fixture tokens in 24 production assets.
- **Fixture Integrity:** PASS — 20 rows, canonical 77 features, SHA-256 match, 12/3/5 distribution.
- **Color Contrast Audit:** PASS — 40 pass/exempt, 1 documented design constraint, 0 fail.
- **Accessibility Audit:** `npm run check:a11y` PASS.
- **Visual Audit:** `npm run audit:visual -- --check` PASS — all 7 pairs compared, no missing/blank captures.
- **Benchmark Copy:** `npm run copy:benchmarks` PASS — exactly 5 files, SHA-256 verified.
- **Dependency Invariant:** one added script line, zero dependency changes.

### Visual audit metrics

| Screen | MeanAbsDiff | Diff% | Height ratio |
|---|---|---|---|
| Live Monitor — desktop | 18.01 | 16.9% | 0.866 |
| Alerts inbox — desktop | 21.37 | 23.8% | 0.961 |
| Alert detail — desktop | 24.84 | 25.1% | 0.754 |
| Engine health — desktop | 20.15 | 32.0% | 0.609 |
| Connect & export — desktop | 35.80 | 35.7% | 0.762 |
| Live Monitor — mobile | 23.37 | 30.9% | 1.359 |
| Alert detail — mobile | 40.99 | 34.6% | 2.304 |

Generated with `code` metadata, no date.

---

## 5. Lessons

1. **A pixel score is only meaningful once the causes are named.** Plum-vs-cobalt accent, reference content density, and framed-mobile framing explain almost all of the delta; reporting the numbers without those names would be misleading.
2. **Capture geometry must be controlled, not inherited.** Rendering inside a fixed-width iframe made 1440px/375px captures reproducible regardless of the host window.
3. **Flex children need `min-w-0` to shrink.** The 1440px overflow was a classic min-content trap in a flex column, not a token or breakpoint bug.
4. **Crop the frame, not just the content.** Stitch mobile exports are phone mocks on a wide canvas; cropping to the content bounding box prevents the surrounding canvas from dominating the metric.
5. **A zero-dependency codec is viable.** Node's `zlib` plus a small CRC32 is enough to decode, diff, and re-encode the PNGs this audit needs — no image library required.

---
*Summary compiled. Phase 13-06 complete. Phase 13 complete (6/6).*
