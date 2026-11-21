# Phase 13-03 Summary: Telemetry Adapters, Liveness Poller & Flow Replay

**Milestone:** 13 — Sentinel UI  
**Phase:** 13-03 — Telemetry Data Adapters, Liveness Poller, Alert Correlation & Dev Replay  
**Execution Date:** 2026-11-19  
**Git Branch:** `ui/phase-13`  

---

## 1. What Was Built Per Task

### Task 13-03-01: Threshold Loader & Fail-Closed Calibration
- **Files:** `frontend/src/services/thresholds.ts`, `frontend/src/services/thresholds.test.ts`
- **Deliverables:**
  - `loadThresholds()`: Fetches and parses `/data/threshold_calibration.json`. Validates finite bounds (`0 < suspicious_lower_bound < decision_threshold <= 1.0`). Throws typed `ThresholdLoadError` on missing file, unparseable JSON, or invalid bounds. Never falls back to optimistic defaults.
  - `classifySeverity(fused_risk, is_threat, thresholds)`: Single authority for flow classification. Returns `undefined` when thresholds are null (strict fail-closed non-classification). Returns `'threat'` if `is_threat || fused_risk >= decision_threshold`, `'suspicious'` if `fused_risk >= suspicious_lower_bound`, else `'safe'`.
  - 14 comprehensive unit tests asserting all threshold validation boundaries.

### Task 13-03-02: Alert Correlation & Sliding Inactivity Engine
- **Files:** `frontend/src/services/alertCorrelation.ts`, `frontend/src/services/alertCorrelation.test.ts`
- **Deliverables:**
  - `correlateFlows()`: Aggregates flows with $\text{fused\_risk} \ge \text{suspicious\_lower\_bound}$ by `src_ip`. Sliding 60-second inactivity window (inactivity $> 60\text{ s}$ splits into a new alert). Max 15-minute ($900\text{ s}$) alert duration cap. Tracks unique destination IPs, peak fused risk, flow count, and chronological flow list.
  - `sweepExpiredAlerts()`: Sweeps ongoing alerts every 5 s; transitions alerts to `status: 'Ended'` after 60 s of silence or when duration reaches 15 minutes.
  - `evictAlerts()`: Caps active alerts to bounded memory (100 alerts max). Drops oldest Ended alerts first; returns `evictedCount` so "N older alerts not shown" can be displayed.
  - Documents responder flow splitting limitation (`src_ip` server responder flows).
  - 19 unit tests asserting grouping, time-bounding, clock-offset adjustment, and eviction.

### Task 13-03-03: Health Polling, Liveness Authority & Dev Replay
- **Files:** `frontend/src/services/healthPoller.ts`, `frontend/src/services/healthPoller.test.ts`, `frontend/src/dev/replay.ts`, `frontend/src/dev/replay.test.ts`, `frontend/src/dev/fixtures.test.ts`, `frontend/scripts/check_fixture_integrity.mjs`, `frontend/src/dev/fixtures/sample_flows.json`, `frontend/src/dev/fixtures/sample_flows_provenance.json`, `scripts/extract_sample_flows.py`
- **Deliverables:**
  - `HealthPoller`: 5-second polling liveness authority with 2.5-second `AbortController` timeout. Immediate transition `loading → disconnected` on dead backend (first poll failure). 3 consecutive missed polls to transition `connected → disconnected`. Immediate recovery on first successful poll. Manual `retryConnection()` aborts in-flight hanging requests and reloads thresholds.
  - `rebaseFlowTimestamps()`: Pure timestamp rebasing preserving relative inter-flow spacing (shifts all rows by a single constant so the final flow lands at `nowSeconds`).
  - `chunkFlows()`: Splits flows into batches $\le 1000$ (enforcing `schemas.py` limit).
  - `runReplay()`: Executes deterministic replay against `postPredictBatch()`, mapping predictions to typed `FlowRecord` objects with `isSample: true`.
  - Margin-selected 20-row fixture from `data/processed/std_test.parquet` with exact float serialization: 12 Safe, 3 Suspicious, 5 Threat.
  - `check_fixture_integrity.mjs`: Pure Node script verifying 77 finite features, provenance SHA-256 match, 12/3/5 class mix, and model file hashes under `saved_models/`.

### Task 13-03-04: Telemetry Context, State Reducer, Hero Derivation & Demo Mode
- **Files:** `frontend/src/context/telemetryReducer.ts`, `frontend/src/context/telemetryReducer.test.ts`, `frontend/src/context/TelemetryContext.tsx`, `frontend/src/context/TelemetryContext.test.tsx`, `frontend/src/services/formatters.ts`, `frontend/src/services/formatters.test.ts`, `frontend/src/types/index.ts`
- **Deliverables:**
  - `telemetryReducer`: Pure reducer managing `TelemetryState` with zero side effects. Time passed explicitly as `nowMs`. Manages bounded collections (max 500 flows, max 100 alerts, max 50 recent latencies). Excludes warm-up batches from latency tracking.
  - `deriveHeroStatus()`: Hero derivation strictly adhering to `design/DESIGN.md` reasons table:
    1. `loading`
    2. `thresholds_unavailable` (fail-closed if thresholds null or load error)
    3. `degraded` (engine healthy but `!model_readiness` or 503)
    4. `unreachable` (`connection === 'disconnected'`)
    5. `threat` (Ongoing threat alerts)
    6. `suspicious` (Ongoing suspicious alerts)
    7. `idle` (no traffic ever, or stale traffic $\ge 5$ minutes ago)
    8. `safe` (ONLY when engine healthy AND traffic received within 5 minutes AND zero active alerts)
    - Evicted alert count appended: `" (N older alerts not shown)"`.
  - `TelemetryContext`: Wires `HealthPoller`, `loadThresholds`, alert sweeper (5s interval), and 100ms micro-batch buffer for `ingestFlows`. Clean unmount teardown.
  - Demo Mode: Activated via `VITE_DEMO_MODE=true` or `toggleDemoMode()`. NEVER activates silently when engine is disconnected. Persistent sticky top banner: `"Demo Mode: simulated data"`.
  - Plain-language formatters: `formatPort` (port 0 = `'n/a'`), `formatProtocol` (`isReplay = true` returns `'TCP (assumed)'`), `formatEncryptionChip` (returns `"Likely encrypted (based on port 443)"` only when port is 443 AND flow is not simulated).

---

## 2. Deviations from Original Plan

1. **Rolling Latency Buffer Size:** Capped at 50 samples (user direction: "rolling latency buffer of 50 (warm-up batch excluded)") instead of the originally planned 100 samples.
2. **Replay Rebase Strategy:** Replaced synthetic inter-flow re-spacing with constant-offset shifting (`shift = nowSeconds - lastTs`), preserving exact empirical relative gaps between flows.
3. **Fixture Floating-Point Precision:** Replaced 6-decimal rounding with full-precision repr-faithful serialization (`float.hex` or exact string representation) to prevent false-alarm rate drift from feature clipping.
4. **Fixture Selection Margin:** Selected 3 Suspicious rows with fused risk margin $\ge 0.01$ away from both 0.35 and 0.45 boundaries to guarantee robustness against micro-differences in hardware/BLAS float operations.
5. **Fixture Integrity Validator:** Implemented as a standalone, zero-dependency pure Node.js script (`check_fixture_integrity.mjs`) rather than a hybrid Python script, enabling fast CI execution without Python venv activation.

---

## 3. Score-Path & Standardized-Features Findings (Future Backend Work)

Detailed in `.planning/phases/13-sentinel-ui/13-03-SCORE-PATH.md`:
1. **Pipeline In-Process vs Parquet Direct Equivalence:**
   - On the 20 fixture rows, in-process scoring via `StreamingInferencePipeline` matches direct model scoring to within $< 10^{-7}$ absolute difference when full floating-point precision is preserved.
   - Truncating/rounding features to 6 decimals caused significant score drift: the false-alarm rate on a 50,000-row sample shifted from **3.83%** (unrounded) to **5.55%** (rounded to 6 decimals).
   - **Requirement:** Frontend clients and dev replay fixtures must transmit full-precision unrounded floats.
2. **Feature Space Expectation:**
   - `StreamFeatureNormalizer` expects raw input features matching `src/streaming/feature_normalizer.py`. It applies median imputation and standard scaling in-process. The `/predict` API takes raw flow metrics, standardizes them internally, and feeds them to XGBoost and UEBA autoencoder models.
   - Future backend recommendation: Document feature ordering and standardization semantics in OpenAPI schema definitions (`schemas.py`).

---

## 4. Requirement Amendments Applied

1. **Amendment 1 (Ports & Protocol Truthfulness):** Replay envelopes take `dst_port`, `src_port`, and `protocol` from the dataset row where available. Protocol for simulated flows formats as `"TCP (assumed)"`. Ports of 0 format as `"n/a"`.
2. **Amendment 2 (Encryption Chip Restriction):** The `"Likely encrypted (based on port 443)"` chip is shown ONLY if `dst_port === 443` AND `isSample === false`. Simulated and replay flows never claim encryption.
3. **Amendment 3 (Demo Mode Safety Invariant):** Demo Mode never turns on automatically. An unreachable engine with Demo Mode off shows `"Can't reach the detection engine"` with a Retry button and 0 flows; it never falls back to demo data.
4. **Amendment 4 (Replay Timestamps & Margins):** Replay timestamps preserve relative intervals; the 5 Threat flows occur within 60 s from a single source IP.
5. **Amendment 5 (Safe Hero Non-Simulated Traffic Invariant & Stream Chip Wording):**
   - "Safe" (`"Your network looks safe"`) strictly requires a healthy engine AND at least one non-simulated flow (`isSample !== true`) scored within the last 5 minutes AND zero active Suspicious/Threat alerts.
   - Replay or Demo flows (`isSample === true`) never produce "safe". When only simulated flows exist and no alerts are active, the hero stays neutral (`idle`) with subline `"Replay finished: simulated data only."`.
   - `formatStreamChip`: updated from `"Live Alert Stream: Active"` to `"Engine reachable"` / `"Engine unreachable"` to avoid claiming a live stream client exists when stream ingestion is deferred.

---

## 5. Adversarial Code Review (13-03-CODE-REVIEW.md) Decisions & Remediations

All 14 review findings were investigated and resolved test-first:
- **CR-01 (P1):** Restored fail-closed threshold validation in `telemetryReducer.ts`.
- **CR-02 (P1):** Plumbed threshold reloading via `loadThresholds()` inside `retryConnection()` in `TelemetryContext.tsx` when thresholds were unavailable.
- **CR-03 (P1):** Added `lastLiveFlowReceivedClientMs` to `TelemetryState` and reducer, guaranteeing simulated flows never drive hero to "safe".
- **CR-04 (P2):** Restored port 0 formatter returning `"n/a"`.
- **CR-05 (P2):** Restored sweep interval teardown in `TelemetryContext.tsx` cleanup.
- **CR-06 (P2):** Purged all synthetic flows and alerts upon toggling Demo Mode off in `telemetryReducer.ts`.
- **CR-07 (P2):** `SET_CONNECTION` payload requires real `nowMs: number`, fixing idle elapsed minutes calculation on reconnect.
- **CR-08 (P2):** `HealthPoller.ts` skips failure count increment on aborted in-flight requests.
- **CR-09 (P2):** Updated stream chip to `"Engine reachable"` / `"Engine unreachable"`.
- **CR-10 (P2):** Mounted `StatusHero` in `TelemetryContext.test.tsx` and asserted actual `.sr-only` live region text changes once per `(heroStatus, reason)` change and not on idle ticks.
- **CR-11 (P3):** `formatPlainMeaning` uses `formatProtocol(flow.protocol, flow.isSample)` to reflect assumed protocol for sample flows.
- **CR-12 (P3):** `generateUniqueAlertId` uses deterministic sequence suffix avoiding collision on same IP / second.
- **CR-13 (P3):** Removed impure default `nowMs = Date.now()` from `computeClockOffsetMs`.
- **CR-14 (P3):** `classifySeverity` returns `undefined` for `NaN` or non-finite values.

---

## 6. Checksum Mutations Verified (Strict Baseline Protocol)

All 6 mutations were executed using the strict baseline mutation protocol (baseline manifest stored outside the repo before mutation, backup before mutating, observe specific test failure, restore, verify SHA-256 equals the **baseline manifest entry**, and run the full 156-test suite after every restore):

1. **Mutation 1 (`classifySeverity returns 'safe' for NaN`):**
   - Target: `frontend/src/services/thresholds.ts`
   - Baseline SHA-256: `1802E4F93DD1DC3EAB66E640EA7E0E8DD979C94CC6938BD8FAA256230EFD1F41`
   - Test Failure: `src/services/thresholds.test.ts` > `rule: classifySeverity returns undefined for NaN or non-finite fused_risk (never safe)` (expected `undefined`, received `'safe'`).
   - Restored and verified equal to baseline manifest. Full test suite: 156/156 passed.
2. **Mutation 2 (`an aborted poll counts as a failure`):**
   - Target: `frontend/src/services/healthPoller.ts`
   - Baseline SHA-256: `822D30EFAA2BADE58F0052F87901C7648B1A37CB26CC7A91FB95705E95A99079`
   - Test Failure: `src/services/healthPoller.test.ts` > `rule: aborted in-flight poll via retryConnection is not counted as a failure and does not trigger disconnected transition` (expected `['disconnected:unreachable']` to not include `'disconnected:unreachable'`).
   - Restored and verified equal to baseline manifest. Full test suite: 156/156 passed.
3. **Mutation 3 (`null-threshold guard disabled`):**
   - Target: `frontend/src/context/telemetryReducer.ts`
   - Baseline SHA-256: `09FE94DD5A817BD5BDB0C3290CF9289A97303ACE1F0353C44CF1058E1B4D0D3F`
   - Test Failure: `src/context/telemetryReducer.test.ts` > `rule: fail closed if thresholds are null (reason thresholds_unavailable, never safe)` (expected `'disconnected'`, received `'idle'`).
   - Restored and verified equal to baseline manifest. Full test suite: 156/156 passed.
4. **Mutation 4 (`port 0 shown as "0"`):**
   - Target: `frontend/src/services/formatters.ts`
   - Baseline SHA-256: `F7C973BC753B6529D3F8BA4C64B1C62D616DD22F32E48675DB78EB12FC35E490`
   - Test Failure: `src/services/formatters.test.ts` > `rule: port 0 shows n/a` (expected `'n/a'`, received `'0'`).
   - Restored and verified equal to baseline manifest. Full test suite: 156/156 passed.
5. **Mutation 5 (`sweeper interval not cleared on unmount`):**
   - Target: `frontend/src/context/TelemetryContext.tsx`
   - Baseline SHA-256: `CDEC273A2B092CFA3C0EB5840627F7D022A2A194594AB9C76963EDDFE828C81F`
   - Test Failure: `src/context/TelemetryContext.test.tsx` > `rule: unmount leaves no timers (vi.getTimerCount() === 0)` (expected `0`, received `1`).
   - Restored and verified equal to baseline manifest. Full test suite: 156/156 passed.
6. **Mutation 6 (`simulated flow sets the live-flow timestamp`):**
   - Target: `frontend/src/context/telemetryReducer.ts`
   - Baseline SHA-256: `09FE94DD5A817BD5BDB0C3290CF9289A97303ACE1F0353C44CF1058E1B4D0D3F`
   - Test Failure: `src/context/telemetryReducer.test.ts` > `rule: simulated-only flows never reach safe (test live only, replay only, mixed, demo)` (expected `'idle'`, received `'safe'`).
   - Restored and verified equal to baseline manifest. Full test suite: 156/156 passed.

Post-mutation verification:
- `node` comparison of all 94 files against the baseline manifest: 0 differences (all 94 files match baseline SHA-256 exactly).
- `grep -rn "if (false\|false &&" frontend/src`: 0 matches.

---

## 7. Lessons

1. **Stale Backups Invalidate Checksum Proofs:**
   A restored file matching the SHA-256 of its temporary backup proves only that the restore script executed; it proves nothing about correctness if the backup was taken from a stale, unpatched, or already mutated state. 
2. **External Baseline Manifest Requirement:**
   Before running any mutations, a complete SHA-256 manifest across all project files must be generated from a known, fully green state and persisted outside the repository. Restores must verify equality against the baseline manifest entry, not an ad-hoc local copy.
3. **Full Suite Re-run Discipline:**
   Running only the targeted test file after a restore creates blind spots where regressions in other files or cross-service interactions go unnoticed. The full test suite (`npm test -- --run`) must be executed after every single mutation restore.

---

## 8. Verification Results

- **TypeScript Typecheck:** `tsc -b --noEmit` exited with 0 errors.
- **Unit & Integration Tests:** 156 tests across 20 test files passing (10 net new tests vs last commit).
- **Production Bundle Build:** Succeeded (`dist/assets/index-B6aNcbmQ.js` 142.78 kB, `dist/assets/index-Bli02IpH.css` 28.39 kB).
- **Tailwind Class Audit:** 0 missing/uncompiled classes across 25 source files.
- **Color Contrast Audit:** 41 pairs evaluated: 40 pass/exempt, 1 documented design constraint (`chart-baseline` on `surface-sunken`).
- **Build Asset Leak Check:** Passed: 0 fixture tokens leaked into production assets.
- **Fixture Integrity:** Passed: 20 rows, canonical 77 features, exact SHA-256 match, 12/3/5 class distribution.
- **Dependency Invariant:** `git diff frontend/package.json` empty (zero new npm dependencies).

---

## 9. Fresh-Context Code Review Summary

Independent adversarial review written to `.planning/phases/13-sentinel-ui/13-03-CODE-REVIEW.md`:
- **Total Findings:** 14 (3 P1, 7 P2, 4 P3).
- **Key Blockers to Address in Plan 13-04 Preflight / Task 13-04-00:**
  1. `CR-01 (P1)`: Ensure fail-closed threshold check is fully active in `telemetryReducer.ts`.
  2. `CR-02 (P1)`: Wire `HealthPoller.retryConnection()` so reloaded thresholds dispatch `SET_THRESHOLDS` to `TelemetryContext`.
  3. `CR-03 (P1)`: Prevent simulated/replay flows from updating `lastFlowReceivedClientMs` for live hero status ("Your network looks safe").
  4. `CR-06 (P2)`: Clear synthetic flows/alerts when Demo Mode is toggled off.
  5. `CR-10 (P2)`: Mount `StatusHero` in `TelemetryContext.test.tsx` to assert real DOM `aria-live` region updates.

---
*Summary compiled. Phase 13-03 complete.*

