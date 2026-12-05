# 13-03 Finding Map: Canonical Cross-Review Traceability Matrix

This document maps every finding from `13-03-REVIEW.md` (Review 1), `13-03-REVIEW-2.md` (Review 2), `13-03-REVIEW-3.md` (Review 3), and user Amendments 2a–2f to its corresponding implementation task, verification test file, and exact line numbers in `.planning/phases/13-sentinel-ui/13-03-PLAN.md`.

---

## 1. Review 1 Findings (`13-03-REVIEW.md`)

| Finding ID | Description | Plan Task | Implementation & Test Files | Plan Line Numbers (`13-03-PLAN.md`) | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **R1-P1-1** | `EngineHealth.models_loaded` schema mismatch (`dict[str, bool]` typed as `Record<string, boolean>`) | Task 13-03-01 | `types/index.ts`, `api.ts` | L46, L221–227 | Covered |
| **R1-P1-2** | Memory leak in `Alert.flows`: unbounded growth over 15m; must cap at 50 most recent flows | Task 13-03-01, 13-03-02 | `types/index.ts`, `services/alertCorrelation.ts`, `alertCorrelation.test.ts` | L49, L268, L384, L403 | Covered |
| **R1-P1-3** | Unhandled null pointer in `correlateFlows` when thresholds are null | Task 13-03-02 | `services/alertCorrelation.ts`, `alertCorrelation.test.ts` | L47, L368–373, L400 | Covered |
| **R1-P2-1** | Reducer purity: `Date.now()` and random UUIDs prohibited in reducer; pass `nowMs` in payload | Task 13-03-04 | `context/telemetryReducer.ts`, `telemetryReducer.test.ts` | L50, L506–515, L550 | Covered |
| **R1-P2-2** | Decouple HTTP client (`postPredictBatch`) from application threshold mapping | Task 13-03-03 | `services/api.ts`, `services/formatters.ts` | L431–446 | Covered |
| **R1-P2-3** | Monotonic timestamps on out-of-order flows: `first_seen` uses min, `last_seen` uses max | Task 13-03-02 | `services/alertCorrelation.ts`, `alertCorrelation.test.ts` | L379–381, L402 | Covered |
| **R1-P2-4** | Startup polling failure: transition directly from `loading` to `disconnected` on first failure (no 15s wait) | Task 13-03-03 | `context/TelemetryContext.tsx`, `TelemetryContext.test.tsx` | L451–452, L595 | Covered |
| **R1-P2-5** | Mandatory timer cleanup on unmount: `clearInterval`, `clearTimeout`, and `.abort()` on AbortController | Task 13-03-04 | `context/TelemetryContext.tsx`, `TelemetryContext.test.tsx` | L576–580 | Covered |
| **R1-P2-6** | Formatter for rolling p95 latency (`formatP95Latency`) with 10-sample calibration state | Task 13-03-02 | `services/formatters.ts`, `formatters.test.ts` | L54, L341–344, L359 | Covered |
| **R1-P2-7** | Strict Vitest teardown hooks: `restoreAllMocks()`, `unstubAllGlobals()`, and `useRealTimers()` | Task 13-03-04 | `context/TelemetryContext.test.tsx`, `telemetryReducer.test.ts` | L56, L587–591 | Covered |
| **R1-P3-1** | `StatusHeroProps` optionality for `idle` default copy | Task 13-03-01 | `components/StatusHero.tsx`, `StatusHero.test.tsx` | L280–287 | Covered |
| **R1-P3-2** | `ThresholdConfig` vs `threshold_calibration.json` field alignment (`calibration_date \|\| generated_at`) | Task 13-03-01, 13-03-02 | `types/index.ts`, `services/thresholds.ts` | L217, L321 | Covered |
| **R1-P3-3** | Dev replay tree-shaking guard: ensure production bundle excludes `sample_flows.json` | Task 13-03-01 | `scripts/check_build_assets.mjs` | L12, L72, L167–170, L607, L620 | Covered |

---

## 2. Review 2 Findings (`13-03-REVIEW-2.md`)

| Finding ID | Description | Plan Task | Implementation & Test Files | Plan Line Numbers (`13-03-PLAN.md`) | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **R2-P1-1** | Replay fixture timestamps re-based dynamically to current wall-clock to avoid sweeper termination | Task 13-03-03 | `frontend/src/dev/replay.ts`, `TelemetryContext.test.tsx` | L66, L467–469 | Covered |
| **R2-P1-2** | 100-alert cap enforced synchronously on batch ingestion with priority eviction (Ended oldest first, then lowest risk Ongoing; never Ongoing Threat) | Task 13-03-02, 13-03-04 | `services/alertCorrelation.ts`, `context/telemetryReducer.ts`, `alertCorrelation.test.ts` | L61, L128, L395–401, L408, L511 | Covered |
| **R2-P1-3** | Cap `alert.destination_ips` at 50 unique entries; track total cardinality in `destination_count` | Task 13-03-01, 13-03-02 | `types/index.ts`, `services/alertCorrelation.ts`, `alertCorrelation.test.ts` | L263–264, L382, L410 | Covered |
| **R2-P1-4** | HeroStatus derivation handles degraded backend (`!model_readiness` or `status !== 'healthy'`) | Task 13-03-04 | `context/telemetryReducer.ts`, `telemetryReducer.test.ts` | L523–527, L553 | Covered |
| **R2-P1-5** | Frontend types for backend schemas: `FlowInputRecord`, `PredictionResponse`, `BatchPredictResponse` matching `src/service/schemas.py` | Task 13-03-01 | `types/index.ts` | L187–213 | Covered |
| **R2-P1-6** | CONCEPTS.md Section 7.1 reconciliation: strict non-classification supersedes "Suspicious by default" | Context / Plan | `13-03-CONCEPTS.md`, `13-03-PLAN.md` | L47, L368–373, L441 | Covered |
| **R2-P2-1** | Inter-flow silence gap ($> 60\text{s}$) & 15m duration ceiling end ongoing alert and start new alert | Task 13-03-02 | `services/alertCorrelation.ts`, `alertCorrelation.test.ts` | L376–378 | Covered |
| **R2-P2-2** | Explicitly define `TelemetryContextValue` interface including `triggerDevReplay` | Task 13-03-04 | `context/TelemetryContext.tsx` | L67, L560–568 | Covered |
| **R2-P2-3** | Client clock offset clamped to `[-300s, +300s]`; safe fallback to 0 on `NaN` | Task 13-03-03 | `services/api.ts`, `context/telemetryReducer.ts` | L65, L131, L458–459 | Covered |
| **R2-P2-4** | `retryConnection()` re-invokes `loadThresholds()` when `thresholdError` exists | Task 13-03-03 | `context/TelemetryContext.tsx`, `TelemetryContext.test.tsx` | L60, L462–464 | Covered |
| **R2-P2-5** | Active `AbortController` aborted on manual retry before dispatching new `/health` poll | Task 13-03-03 | `context/TelemetryContext.tsx` | L60, L461 | Covered |
| **R2-P2-6** | Hero copy derivation defined for all severities: threat, suspicious, safe, and idle | Task 13-03-04 | `context/telemetryReducer.ts`, `telemetryReducer.test.ts` | L529–544 | Covered |
| **R2-P2-7** | Add `frontend/src/dev/replay.ts` to plan frontmatter `files_modified` and `artifacts` | Frontmatter | `13-03-PLAN.md` | L29, L81 | Covered |
| **R2-P3-1** | Dedicated visually-hidden announcement region (`<div className="sr-only" ...>`) updating once per transition | Task 13-03-01 | `components/StatusHero.tsx`, `StatusHero.test.tsx` | L64, L130, L297–305 | Covered |
| **R2-P3-2** | Fixture generator uses explicit `open(..., 'w', newline='\n')` to avoid CRLF comparison drift | Task 13-03-01 | `scripts/generate_sample_flows.py` | L159 | Covered |
| **R2-P3-3** | Rolling p95 sorts only finite non-negative numbers: `filter(l => Number.isFinite(l) && l >= 0)` | Task 13-03-02, 13-03-04 | `services/formatters.ts`, `context/telemetryReducer.ts` | L344, L548 | Covered |
| **R2-P3-4** | Register `"check:fixture"` and `"check:assets"` npm scripts in `frontend/package.json` | Task 13-03-01 | `frontend/package.json` | L163 | Covered |

---

## 3. Review 3 Findings (`13-03-REVIEW-3.md`)

| Finding ID | Description | Plan Task | Implementation & Test Files | Plan Line Numbers (`13-03-PLAN.md`) | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **R3-P1-1** | `TelemetryState` TypeScript interface in Task 13-03-04 explicitly includes `disconnectedReason` and `evicted_alert_count` | Task 13-03-04 | `context/telemetryReducer.ts` | L58, L134, L489, L496 | Covered |
| **R3-P1-2** | `formatEngineStatus(connection: ConnectionState, reason?: DisconnectedReason \| null): string` signature and truth rule | Task 13-03-02 | `services/formatters.ts`, `formatters.test.ts` | L58, L135, L345–353, L360–361 | Covered |
| **R3-P1-3** | `fetchHealth` inspects HTTP 503 for `HealthResponse` in `body.detail` to detect degraded engine; unparseable body or network errors throw | Task 13-03-03 | `services/api.ts`, `services/api.test.ts` | L59, L136, L424–427, L435–439 | Covered |
| **R3-P2-1** | Visible hero card carries NO `aria-live`; sibling `sr-only` element is the sole live region; 13-02 test rewritten to assert exactly one live region | Task 13-03-01 | `components/StatusHero.tsx`, `StatusHero.test.tsx`, `design/DESIGN.md` | L64, L130, L295–305 | Covered |
| **R3-P2-2** | Shallow clone before sorting in `correlateFlows`: `const sortedFlows = [...newFlows].sort(...)` to preserve reducer purity | Task 13-03-02 | `services/alertCorrelation.ts`, `alertCorrelation.test.ts` | L63, L129, L367 | Covered |
| **R3-P2-3** | Pure helper `evictAlerts(alerts, cap=100)` exported from `alertCorrelation.ts`; reducer calls it synchronously and appends `" (${evicted_alert_count} older alert(s) not shown)"` to `heroSubline` | Task 13-03-02, 13-03-04 | `services/alertCorrelation.ts`, `context/telemetryReducer.ts`, `telemetryReducer.test.ts` | L61, L128, L395–401, L408, L511, L545–546, L557 | Covered |
| **R3-P3-1** | JavaScript `NaN` clamping trap avoided via `Number.isFinite(rawOffset) ? Math.max(-300_000, Math.min(300_000, rawOffset)) : 0` | Task 13-03-03 | `services/api.ts`, `context/telemetryReducer.ts` | L65, L131, L458–459 | Covered |
| **R3-P3-2** | Replay fixture shallow-cloned before mutating timestamps to avoid dirtying module cache across runs | Task 13-03-03 | `frontend/src/dev/replay.ts` | L66, L132, L468–469 | Covered |

---

## 4. User Amendments (Decisions 2a to 2f)

| Amendment ID | Description | Plan Task | Implementation & Test Files | Plan Line Numbers (`13-03-PLAN.md`) | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Amend-2a** | Alert-cap priority eviction (never evict Ongoing Threat while lower-severity Ongoing exists); track `evicted_alert_count`; show "N older alerts not shown" | Task 13-03-02, 13-03-04 | `services/alertCorrelation.ts`, `context/telemetryReducer.ts` | L61–62, L128, L395–401, L408, L511, L545–546, L557 | Covered |
| **Amend-2b** | Out-of-order batch handling: sort incoming batch by `flow.timestamp` ascending before correlation | Task 13-03-02 | `services/alertCorrelation.ts`, `alertCorrelation.test.ts` | L63, L129, L367, L409 | Covered |
| **Amend-2c** | StatusHero announcement region updates once per status transition; test verifies fake timer advancing 1m on idle does not trigger second announcement | Task 13-03-01 | `components/StatusHero.tsx`, `StatusHero.test.tsx` | L64, L130, L297–305 | Covered |
| **Amend-2d** | Clock offset clamped to `[-300s, +300s]`; invalid offset falls back to 0 | Task 13-03-03 | `services/api.ts`, `context/telemetryReducer.ts` | L65, L131, L458–459 | Covered |
| **Amend-2e** | Replay fixture timestamps re-based to current wall-clock; flows marked `isSample: true` | Task 13-03-03 | `frontend/src/dev/replay.ts` | L66, L132, L467–473 | Covered |
| **Amend-2f** | Replay respects `BatchPredictRequest.max_length = 1000` limit from `src/service/schemas.py` | Task 13-03-03 | `frontend/src/dev/replay.ts` | L66, L133, L470–471 | Covered |

---

## Summary of Findings Coverage
- **Total Tracked Findings & Amendments:** 39 items
- **Missing Items:** 0
- **Covered Items:** 39
- **Confirmation of Specific Requirements:**
  - `FlowInputRecord`, `PredictionResponse`, `BatchPredictResponse` defined in `types/index.ts` matching `schemas.py`: **Confirmed (L187–213)**
  - `retryConnection()` aborts in-flight poll and re-loads thresholds if missing: **Confirmed (L60, L461–464)**
  - Generator explicit `newline='\n'` for deterministic CRLF comparison: **Confirmed (L159)**
  - NaN-safe rolling p95 sort filtering non-negative finite numbers: **Confirmed (L344, L548)**
  - `check:fixture` and `check:assets` scripts registered in `package.json`: **Confirmed (L163)**

