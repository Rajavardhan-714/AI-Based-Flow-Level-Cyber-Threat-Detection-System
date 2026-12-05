# Phase 13-04 Summary: Seven Stitch Screens, No Fake Controls & Dynamic Model Health

**Milestone:** 13 — Sentinel UI  
**Phase:** 13-04 — 7 Stitch Screen Implementations, Hash Routing, App Shell & Model Health  
**Execution Date:** 2026-12-05  
**Git Branch:** `ui/phase-13`  

---

## 1. What Was Built Per Task

### Task 13-04-01: Dependency-Free Router, App Shell & Honest Action Gating
- **Files:** `frontend/src/router.tsx`, `frontend/src/router.test.ts`, `frontend/src/components/AppShell.tsx`, `frontend/src/services/actions.ts`, `frontend/src/App.tsx`, `frontend/src/components/index.ts`
- **Deliverables:**
  - `parseRoute()` / `routeHref()` pure functions and a `useHashRoute()` hook built on `hashchange`. Routes: `#/monitor` (default), `#/alerts`, `#/alerts/:id`, `#/health`, `#/connect`; unknown paths fall back to Monitor. No router dependency.
  - `AppShell`: skip link as the first focusable element, sticky top bar (wordmark, live engine status, Demo Mode toggle, sample-data chip, replay notice), desktop sidebar, tablet top nav, and mobile bottom tabs. Active items carry `aria-current="page"`.
  - `actions.ts`: `NOT_CONNECTED_REASON`, `SAMPLE_ACTION_NOTE`, and `gateReason(isDemoMode)` — the single authority for endpoint-less controls.
  - `App.tsx` wraps routed screens in `TelemetryProvider` + `AppShell`, and preserves the DEV-only `?gallery` shortcut.
  - 5 router unit tests covering defaults, decoding, fallbacks, and href round-trips.

### Task 13-04-02: Dynamic Model Health, Export Payloads & View Models
- **Files:** `frontend/src/hooks/useBenchmarks.ts`, `frontend/src/services/modelHealth.ts`, `frontend/src/services/exportPayload.ts`, `frontend/src/services/viewModels.ts`, plus `modelHealth.test.ts` and `exportPayload.test.ts`
- **Deliverables:**
  - `useBenchmarks()` loads the four approved benchmark JSON files independently, resolves `null` per file on failure, aborts on unmount, and never blocks the screen.
  - `deriveModelHealth()` derives detection accuracy (hardened F1, falling back to calibration precision/recall), disguised-attack accuracy at the strongest perturbation, baseline comparison, p95 response speed and target, the resilience series, per-dataset aligned zero-shot rows, and the benchmark timestamp. Every field is null-safe and the function never throws.
  - `buildJsonExport()` / `buildCefExport()` build payloads only from real alert fields and scored flow values. `copyText()` resolves `false` when the Clipboard API is missing or rejects.
  - `flowToTrafficRow()`, `alertToRowTime()`, `confidencePercent()`, `formatUptime()`, and `formatUtcClock()` centralize view-model formatting.
  - 10 unit tests covering metric derivation, malformed input, matrix selection, CEF/JSON output, and clipboard fallback.

### Task 13-04-03: Live Monitor, Alerts Inbox & Alert Detail
- **Files:** `frontend/src/demo/canonical.ts`, `frontend/src/screens/LiveMonitor.tsx`, `frontend/src/screens/Alerts.tsx`, `frontend/src/screens/AlertDetail.tsx`, `frontend/src/screens/screens.test.tsx`
- **Deliverables:**
  - `demo/canonical.ts` is the sole source of canonical Stitch copy (TR-4089, EV-8874-SSH, Finance Server, safe rows, 18 ms, 18/98.4% demo health copy). `displayAlerts/displayRows/displayHero/displayLatency` consult it **only** when `state.isDemoMode === true`.
  - **Live Monitor:** StatusHero as the screen `h1`, Review-threat navigation to the worst active threat (or the inbox), response-speed Gauge, Recommended Actions with real vs. gated controls, and a sortable TrafficTable that opens alert detail when a flow belongs to an alert.
  - **Alerts:** `h1 "Alerts"`, All/Threat/Suspicious/Safe filters with real counts, threat-first ordering, Investigate anchors into `#/alerts/:id`, right-rail counts, evicted-alert notice, and an isolate confirmation sheet reachable only in Demo Mode. Empty state never claims safety unless `heroStatus === 'safe'`.
  - **Alert Detail:** `h1 "Alert detail"`, responsive single-column/mobile layout, plain meaning, detection confidence from `peak_fused_risk`, real `xgb_prob` / `ueba_risk` / `fused_risk` signal bars with glossary popovers, route row, encryption chip only via `formatEncryptionChip`, gated Mark safe / Block source, and a real "Send to security tools" CEF copy control disabled when no flow is scored. Unknown ids render a friendly not-found card.
  - 12 screen tests asserting demo labelling, live idle honesty, gated reasons, filters, detail navigation, clipboard copy, and unknown-alert handling.

### Task 13-04-04: Model Health, Connect/Export & Full Verification
- **Files:** `frontend/src/screens/ModelHealth.tsx`, `frontend/src/screens/Connect.tsx`, `frontend/src/screens/index.ts`, `.planning/ROADMAP.md`, `.planning/STATE.md`
- **Deliverables:**
  - **Engine health:** engine status/uptime/models loaded from real `/health`; three dynamic metric panels; resilience Chart from the evasion comparison with SR table; cross-dataset accuracy table from the matrix; last-verified timestamp; plain "Benchmark data unavailable" message instead of fabricated values.
  - **Connect & export:** JSON/CEF segmented control with real local state, preview and Copy built from the newest scored alert (or canonical demo alert), engine reachability chip via `formatStreamChip`, real runtime facts only, endpoint details, and gated Configure / Test / Reset controls.
  - Progress tracking advanced from 3/6 to 4/6 plans.

---

## 2. Deviations from Original Plan

1. **CEF framing:** The first implementation joined CEF header and extension fields with ` | `. CEF requires the header fields to be pipe-delimited but extension key-value pairs to be space-delimited. Corrected to `CEF:0|Vendor|Product|Version|ID|Name|Severity|ext=... ext=...` and tests updated to lock the format.
2. **Canonical Finance Server address:** The reference demo used a TEST-NET-2 (`198.51.100.0/24`) address. Demo content is bundled in production (Demo Mode is a real feature), so `check:assets` correctly flagged it. The canonical Finance Server now uses the private address `10.0.12.82`, preserving the same narrative without leaking fixture-style addresses into `dist/`.
3. **Shell class construction:** Dynamic nav classes moved into small helper functions so the class-audit regex does not walk across JSX boundaries and misread an object key (`screen:`) as a Tailwind variant. All style tokens are unchanged.
4. **Desktop/mobile screens share routes:** `live_monitor_mobile_mist_plum` and `alert_detail_mobile_mist_plum` are responsive projections of `#/monitor` and `#/alerts/:id`, not separate routes, so deep links stay stable and there is no duplicate state.

---

## 3. Requirement Amendments Applied

1. **No Fake Controls (strict):** Mark as safe, Block source, Isolate host, Approve, Test Connection, Reset API Secret, and Configure destination are disabled with `"Not connected to your network yet"` unless Demo Mode is explicitly on. In Demo Mode they report `"Sample data: this action is not connected to your network."` and never mutate real telemetry.
2. **Real export only:** "Send to security tools" copies CEF derived from the selected alert's scored flow. It is disabled when no flow has been scored.
3. **Demo Mode is explicit and labelled:** Demo Mode never activates automatically; while on, the header shows a sample-data chip and every screen labels its figures as sample data.
4. **Fail-closed hero preserved:** 13-03 hero constraints are untouched — disconnected/loading/idle never show "Your network looks safe", and simulated flows never produce "safe".
5. **Dynamic model health:** Detection accuracy, disguised-attack accuracy, response speed, resilience series, dataset table, and last-verified time all come from the approved benchmark JSON. No hardcoded 98.4% or 18 ms appears on the live health screen.
6. **One `h1` per screen:** Monitor uses the StatusHero headline; Alerts, Alert detail, Engine health, and Connect & export each render exactly one `h1`.
7. **Approved breakpoints only:** `mobile`, `tablet`, `desktop`, `wide`; no `sm:`/`md:`/`lg:`/`xl:`.

---

## 4. Verification Results

- **TypeScript Typecheck:** `tsc -b --noEmit` exited 0.
- **Unit & Integration Tests:** 183 tests across 24 test files passing (27 net new vs. 13-03's 156).
- **Production Bundle Build:** Succeeded (`dist/assets/index-BPvJUY6N.js` 240.17 kB, `dist/assets/index-nL0A873q.css` 31.90 kB).
- **Tailwind Class Audit:** 162 token classes across 39 source files; 0 missing/uncompiled; all variant prefixes allow-listed.
- **Build Asset Leak Check:** PASS — 0 fixture tokens / TEST-NET-2 addresses in 24 production assets.
- **Fixture Integrity:** PASS — 20 rows, canonical 77 features, SHA-256 match, 12/3/5 class distribution.
- **Color Contrast Audit:** 41 pairs: 40 pass/exempt, 1 documented design constraint (`chart-baseline` on `surface-sunken`), 0 fail.
- **Dependency Invariant:** `git diff frontend/package.json` empty (zero new npm dependencies).

---

## 5. Lessons

1. **Build guards are part of the design contract:** Demo content that ships in production must not reuse fixture-only address ranges, or the asset-leak guard will (correctly) fail. Demo copy belongs to the product, fixture provenance does not.
2. **CEF is two grammars:** header pipe-delimited, extensions space-delimited. Getting this wrong still passes a substring test unless the test asserts the exact prefix and separators.
3. **Regex-based class audits need simple JSX:** Ternary-laden `className` templates can make a scanner walk across elements. Building class strings just outside JSX keeps both humans and guards happy.
4. **Null-safe derivations beat skeleton values:** Returning `null` and rendering `—` prevents a missing benchmark file from silently becoming a fabricated score.

---
*Summary compiled. Phase 13-04 complete.*
