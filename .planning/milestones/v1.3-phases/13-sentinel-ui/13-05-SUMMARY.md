# Phase 13-05 Summary: One-Shot Motion, Keyboard Navigation & Accessibility Compliance

**Milestone:** 13 — Sentinel UI
**Phase:** 13-05 — Motion Hardening, Keyboard Navigation & Accessibility Audit
**Execution Date:** 2026-12-05
**Git Branch:** `ui/phase-13`

---

## 1. What Was Built Per Task

### Task 13-05-01: Status Settle Once, Reduced-Motion & Preference Media Queries
- **Files:** `frontend/src/index.css`, `frontend/src/hooks/useStatusSettle.ts`, `frontend/src/hooks/useStatusSettle.test.ts`, `frontend/src/components/StatusHero.tsx`, `frontend/src/components/StatusHero.test.tsx`, `frontend/src/components/Button.tsx`
- **Deliverables:**
  - `@keyframes status-settle` (scale + slight rotate, one pass) and `.status-settle-mark` with `animation: … 1 both`. The keyframe has no `infinite` iteration and nothing else in `src/` loops.
  - `@media (prefers-reduced-motion: reduce)` collapses every animation/transition to `0.01ms`, caps iteration count at 1, forces `scroll-behavior: auto`, and disables `.status-settle-mark` outright.
  - `@media (prefers-contrast: more)` strengthens hairline, ink-muted, and surface tokens for near-solid, high-contrast surfaces.
  - `@media (prefers-reduced-transparency: reduce)` makes glass/tray/sheet surfaces solid, deepens the scrim, and removes `backdrop-filter` from `.backdrop-blur-md`.
  - `useStatusSettle(status)` returns `{ settleKey, shouldSettle }`: no settle on mount, none while entering `loading`, exactly one increment per real transition. The key remounts the mark so the CSS animation replays exactly once.
  - `StatusHero` consumes the hook, removes `animate-spin` from the disconnected icon, and keeps the single `sr-only` live region and the fail-closed guards untouched.
  - `Button` removes `animate-spin` from its loading spinner while keeping `aria-busy`, the spinner geometry, and `loadingText`.
  - 5 hook tests + 1 new hero transition test lock the once-only contract.

### Task 13-05-02: Modal Focus Trap, Popover Focus & Focus-Ring Coverage
- **Files:** `frontend/src/hooks/useFocusTrap.ts`, `frontend/src/hooks/useFocusTrap.test.tsx`, `frontend/src/components/AlertSheet.tsx`, `frontend/src/components/AlertSheet.test.tsx`, `frontend/src/components/InfoPopover.tsx`, `frontend/src/components/InfoPopover.test.tsx`, `frontend/src/components/AppShell.tsx`, `frontend/src/screens/Alerts.tsx`, `frontend/src/screens/Connect.tsx`, `frontend/src/screens/AlertDetail.tsx`
- **Deliverables:**
  - `FOCUSABLE_SELECTOR`, `getFocusableElements()`, and `useFocusTrap(isOpen, ref, onEscape)` handle initial focus, Tab/Shift+Tab wrap, Escape dismissal, and restoration to the previously focused element. Body-scroll locking stays separate so the sheet keeps its own behavior.
  - `AlertSheet` now delegates keyboard/focus to the hook, keeps `role="dialog"` / `aria-modal="true"` / scrim dismissal, and adds `focus-visible:ring-offset-2` to its close button.
  - `InfoPopover` moves focus into the panel (`tabIndex={-1}`) on open, restores the trigger on close, and keeps `aria-expanded`, `aria-controls`, `role="dialog"`, Escape, and outside-click dismissal.
  - Focus-visible rings (`focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2`) added to the three AppShell nav helpers, the Alerts filter buttons and back link, the Connect schema buttons, and the Alert Detail back link.
  - 5 focus-trap tests, plus new "focus inward" / "Tab trap" tests for the sheet and popover.

### Task 13-05-03: Automated Accessibility Audit
- **Files:** `frontend/scripts/check_a11y.mjs`, `frontend/package.json`
- **Deliverables:**
  - A zero-dependency Node script (`npm run check:a11y`) that inspects `src/index.css` and `src/**/*.tsx|ts` directly — no browser or build required.
  - It fails on: a missing preference media query or Status Settle keyframes; any `animate-pulse|bounce|ping|spin`; a wrong number of hero live regions or missing settle wiring; a missing modal trap/Escape/popover ARIA contract; a missing skip link or `aria-current`; any interactive file without the focus-visible ring; and any screen with the wrong `<h1>` count.
  - Prints a pass/fail report and exits non-zero on any finding.

### Task 13-05-04: Full Verification & Progress Tracking
- Ran the complete gate suite (see §4), checked UI-05 in `REQUIREMENTS.md`, advanced `ROADMAP.md` / `STATE.md` to 5/6, and wrote this summary.

---

## 2. Deviations from Original Plan

1. **`aria-live` count in the audit:** The first check counted the substring `aria-live`, which also matched the JS-to-DOM `ariaLive` prop name in `StatusHero`. Narrowed to `aria-live=` so only real attributes count. No source change was needed.
2. **Focus-trap test harness:** An unused toggle wrapper was removed from the hook test to satisfy `noUnusedLocals`; the hook itself is unchanged.
3. **Loading icons stay static:** The plan's "no looping motion" rule was applied to the disconnected icon and the button spinner as well, so loading is communicated by `aria-busy` + text rather than a rotating glyph.

---

## 3. Requirement Amendments Applied

1. **Status Settle fires once:** The spring runs on a real status change and rests; there is no `animate-pulse`/`bounce`/`ping`/`spin` anywhere in `src/`.
2. **Preference support:** All three preference media queries are declared with meaningful overrides, not empty stubs.
3. **Keyboard completeness:** The sheet traps Tab/Shift+Tab, closes on Escape, and restores focus; popovers focus inward, close on Escape/outside click, and restore the trigger.
4. **Focus visibility:** Every interactive control carries the focus-ring token with offset, including nav helpers and inline back links.
5. **One live region preserved:** The visible hero still has no `aria-live`; the single `sr-only` sibling remains the sole announcer.
6. **One `h1` per screen preserved:** StatusHero still owns the Monitor `h1`; every other screen renders exactly one.
7. **Zero new dependencies:** `git diff frontend/package.json` shows only the added `check:a11y` script line.

---

## 4. Verification Results

- **TypeScript Typecheck:** `tsc -b --noEmit` exited 0.
- **Unit & Integration Tests:** 196 tests across 26 test files passing (13 net new vs. 13-04's 183).
- **Production Bundle Build:** Succeeded.
- **Tailwind Class Audit:** 41 source files, 162 token classes, 0 missing/uncompiled; all variant prefixes allow-listed.
- **Build Asset Leak Check:** PASS — 0 fixture tokens in 24 production assets.
- **Fixture Integrity:** PASS — 20 rows, canonical 77 features, SHA-256 match, 12/3/5 class distribution.
- **Color Contrast Audit:** PASS — all required pairs meet their thresholds; the documented `chart-baseline`/`surface-sunken` constraint is unchanged.
- **Accessibility Audit:** `npm run check:a11y` PASS — media queries, single live region, focus trap, popover ARIA, skip link, focus rings, and one-h1-per-screen all verified.
- **Dependency Invariant:** `git diff frontend/package.json` = one added script line, zero dependency changes.

---

## 5. Lessons

1. **Motion is a statement of calm:** A one-shot animation keyed by a remounting element is both simpler and safer than a state-driven timer, and it can never drift into a loop.
2. **Extract DOM behavior into hooks:** Pulling the trap, Escape, and focus restoration out of the components made the keyboard contract directly testable and removed duplicated document listeners.
3. **Audit source, not screenshots:** A source-level a11y guard runs in seconds without a browser and catches the exact regressions (looping classes, missing rings, duplicate live regions) that visual review tends to miss.
4. **Prefer attributes over prop names:** Guard scripts should match rendered attributes (`aria-live=`) rather than bare identifiers, or a React prop name will read as a false positive.

---
*Summary compiled. Phase 13-05 complete.*
