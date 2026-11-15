# Implementation Readiness Review Report: Plan 13-03 (Frontend Data Layer)

**Target Plan:** [.planning/phases/13-sentinel-ui/13-03-PLAN.md](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/.planning/phases/13-sentinel-ui/13-03-PLAN.md)  
**Reference Docs:** [.planning/phases/13-sentinel-ui/13-03-CONCEPTS.md](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/.planning/phases/13-sentinel-ui/13-03-CONCEPTS.md), [.planning/REQUIREMENTS.md](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/.planning/REQUIREMENTS.md) (UI-03), [design/DESIGN.md](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/design/DESIGN.md), [src/service/schemas.py](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/src/service/schemas.py), [src/service/routes.py](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/src/service/routes.py)  
**Review Persona:** Pragmatic Tech Lead & Implementing Software Engineer (`egm-implementation-readiness`)  
**Verdict:** `READY_WITH_CONDITIONS` (Upgraded to `READY` upon incorporating conditions into 13-03-PLAN.md)

---

## 1. Summary Verdict

The implementation plan is architecturally sound and adheres tightly to the ratified decisions in `13-03-CONCEPTS.md`, the Stitch design language in `design/DESIGN.md`, and requirement `UI-03`. The Option A architecture (HTTP polling liveness authority + dev batch replay), the additive `'idle'` status, the fail-closed threshold loader, and the 60s/15m alert grouping logic are well designed.

Execution is conditioned upon addressing:
- **3 P1 Blockers:** Backend schema type contract on `EngineHealth.models_loaded`, bounded memory cap on `Alert.flows`, and fail-closed handling in `correlateFlows` when thresholds are null.
- **7 P2 Recommendations:** Reducer purity (`nowMs` passed in payloads), decoupled HTTP transport and telemetry mapping, monotonic alert timestamps, immediate startup failure transition, timer cleanup on unmount, p95 formatter addition, and Vitest teardown hooks.
- **3 P3 Nitpicks:** `StatusHeroProps` optionality for idle defaults, `generated_at` threshold date alignment, and dynamic import tree-shaking guard.

---

## 2. Categorized Findings & Resolutions

### P1 Blockers

#### Finding P1-1: Backend Schema Contract Mismatch on `EngineHealth.models_loaded`
* **Finding:** In `src/service/schemas.py:126` and `src/service/routes.py:70-74`, `HealthResponse.models_loaded` is `dict[str, bool]`. The initial plan typed it as `string[]`, which would cause runtime `TypeError` crashes when downstream components perform array operations.
* **Resolution:** Update `EngineHealth.models_loaded` to `Record<string, boolean>`.

#### Finding P1-2: Unbounded Memory Leak in `Alert.flows` Array
* **Finding:** While the global traffic table in `TelemetryState` is capped at 500 flows, appending all incoming flagged flows to ongoing alerts over 15 minutes could retain up to 90,000 flows in memory under sustained volume.
* **Resolution:** Explicitly cap `alert.flows` to the most recent 50 samples (`[flow, ...existing.flows].slice(0, 50)`) while maintaining the true running `flow_count`.

#### Finding P1-3: Unhandled Null Pointer in `correlateFlows` during Fail-Closed Invariant
* **Finding:** If `/data/threshold_calibration.json` is missing or invalid, `state.thresholds` is `null`. Passing null into `correlateFlows` without null handling would throw `TypeError: Cannot read properties of null (reading 'suspicious_lower_bound')`.
* **Resolution:** Update `correlateFlows` signature to accept `thresholds: ThresholdConfig | null`. If `thresholds === null`, fail closed immediately: treat all inbound flows with risk as `suspicious` and block safe status.

---

### P2 Recommendations

#### Finding P2-1: Reducer Impurity via `Date.now()` and Deterministic Alert IDs
* **Finding:** Calling `Date.now()` or generating random UUIDs inside the reducer violates React 18 Strict Mode double-invocation purity.
* **Resolution:** Pass `nowMs: number` in action payloads (`INGEST_FLOW_BATCH`, `SWEEP_ALERTS`, `SET_HEALTH`). Generate deterministic alert IDs: `alt-${src_ip.replace(/[^a-zA-Z0-9]/g, '_')}-${Math.floor(first_seen_server_ts)}`.

#### Finding P2-2: Missing Parameter Signature in `postPredictBatch` / Mapper Separation
* **Finding:** `postPredictBatch` in `api.ts` shouldn't mix raw HTTP client calls with application-level threshold mapping.
* **Resolution:** Decouple `postPredictBatch(flows: FlowInputRecord[]): Promise<BatchPredictResponse>` from `mapPredictionToFlowRecord(pred, thresholds, clientReceivedMs, isSample): FlowRecord`.

#### Finding P2-3: Alert Correlation Timestamp Invariance on Out-of-Order Flows
* **Finding:** Assigning `last_seen_server_ts = flow.timestamp` could regress timestamps if micro-batch flows arrive out of chronological order.
* **Resolution:** Use `Math.max(existing.last_seen_server_ts, flow.timestamp)` and `Math.min(existing.first_seen_server_ts, flow.timestamp)`.

#### Finding P2-4: Initial Startup Polling Failure State Transition
* **Finding:** Waiting for 3 consecutive 5-second polling misses on initial load would leave the user on a loading spinner for 15 seconds if the engine is offline.
* **Resolution:** On initial mount, if the first `/health` poll fails or times out (2.5s), transition `connectionState` directly to `'disconnected'` so the user is immediately informed.

#### Finding P2-5: Mandatory Cleanup on Unmount for Context Timers
* **Finding:** Concurrent intervals (5s health, 5s sweeper, 100ms micro-batch) leak across test runs and hot module reloads if not cleaned up.
* **Resolution:** Explicitly mandate that the Context `useEffect` cleanup function cancels all intervals, flushes buffers, and aborts pending `AbortController`s.

#### Finding P2-6: Formatter for Rolling p95 Latency
* **Finding:** `formatters.ts` lacked `formatP95Latency`.
* **Resolution:** Add `formatP95Latency(latencyMs: number | null, sampleCount: number): string` showing `'Calibrating (N/100)'` when $N < 10$.

#### Finding P2-7: Vitest Leak Prevention in Test Suites
* **Finding:** Stubbing `fetch` or fake timers without cleanup causes cascade failures across suites.
* **Resolution:** Enforce `afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); vi.useRealTimers(); })` in all test templates.

---

### P3 Nitpicks

#### Finding P3-1: `StatusHeroProps` Optionality for `idle`
* **Finding:** `headline` and `subline` were required props, but `idle` has canonical default copy.
* **Resolution:** Make `headline?: string; subline?: string;` optional in `StatusHeroProps`.

#### Finding P3-2: `ThresholdConfig` vs `threshold_calibration.json` Field Alignment
* **Finding:** `threshold_calibration.json` uses `generated_at`.
* **Resolution:** Add `generated_at?: string;` to `ThresholdConfig`.

#### Finding P3-3: Dev Replay Dynamic Import Tree-Shaking Guard
* **Finding:** Prevent `sample_flows.json` from leaking into production bundle.
* **Resolution:** Use dynamic import `import('../dev/fixtures/sample_flows.json')` behind `if (import.meta.env.DEV)`.

