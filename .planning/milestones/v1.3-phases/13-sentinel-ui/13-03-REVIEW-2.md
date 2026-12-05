# Multi-Persona Review Report 2: Plan 13-03 (Frontend Data Layer)

**Target Document:** [.planning/phases/13-sentinel-ui/13-03-PLAN.md](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/.planning/phases/13-sentinel-ui/13-03-PLAN.md)  
**Reference Docs:** [.planning/phases/13-sentinel-ui/13-03-CONCEPTS.md](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/.planning/phases/13-sentinel-ui/13-03-CONCEPTS.md), [.planning/REQUIREMENTS.md](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/.planning/REQUIREMENTS.md) (UI-03), [design/DESIGN.md](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/design/DESIGN.md), [src/service/schemas.py](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/src/service/schemas.py)  
**Review Personas:** Naive Reader (`egm-comprehension`) & Hostile Design Critic (`egm-design`)  
**Combined Verdict:** `READY_WITH_CONDITIONS`

---

## 1. Stage 1: Comprehension & Naive Reader Audit Summary (`egm-comprehension`)

The Naive Reader confirmed that a reader with no prior context can understand the narrative: Option A polling replaces WebSocket streaming for Phase 13, thresholds are strictly validated before classification, and a pure React `useReducer` distributes single-direction state.

Key Comprehension Findings:
- **P1-1 (TypeScript Contract Gap):** `FlowInputRecord`, `PredictionResponse`, and `BatchPredictResponse` are backend Pydantic models in `src/service/schemas.py`. They must be explicitly defined in `frontend/src/types/index.ts` so `tsc -b` compiles without errors.
- **P1-2 (Replay Timestamp Sweeper Collision):** Fixture flows with fixed epoch `1700000000.0` (Nov 2023) collide with the 60s wall-clock sweeper in 2026, causing all replayed threat alerts to end in 5 seconds and falsely return to "safe".
- **P1-3 (Concepts Reconciliation):** Explicitly clarify in the plan that Plan 13-03's strict non-classification during threshold failure intentionally supersedes CONCEPTS.md Section 7.1.
- **P2-1 to P2-6:** Frontmatter missing `replay.ts`; `nowMs` missing on minor actions; `disconnected` subline and hero copy for active states; `NaN` guards on timestamp parsing; symmetric duration calculation for out-of-order flows; and empty flow ingestion guards.

---

## 2. Stage 2: Hostile Design & Systems Stress-Test Summary (`egm-design`)

The Hostile Design Critic aggressively audited failure modes, race conditions, memory leaks, and edge-case breakdowns.

Key Antagonistic Findings:
- **P1-1 (False Safety on Dev Replay):** Identical to Comprehension finding: the 3-year fixture timestamp causes the background sweeper to end threat alerts immediately, triggering false safety.
- **P1-2 (Alert Store Flooding):** The 100-alert cap was checked only in the 5s sweeper, and only evicted `Ended` alerts. A distributed SYN flood creating 500+ `Ongoing` alerts in one batch bypasses the cap. Must enforce synchronous alert capping in the reducer with explicit eviction order.
- **P1-3 (Unbounded Destination IPs):** `alert.destination_ips` appends deduplicated IPs without an upper bound. Horizontal subnet scans across `/16` or `/8` networks leak memory. Must cap unique IPs to 50 and track total `destination_count`.
- **P1-4 (HeroStatus Fallthrough on Degraded Backend):** When `health.status === 'degraded'` or `health.model_readiness === false`, derivation falls off the `if/else` chain without a defined state.
- **P2-1 (60s Inactivity Window in `correlateFlows`):** Check inter-flow silence gaps ($> 60\text{s}$) between flows within the same batch/replay, not just the 15-minute ceiling.
- **P2-2 (Context API Plumbing):** Explicitly define `TelemetryContextValue` and the replay dispatch hook.
- **P2-3 (Clock Offset Latency & NaN):** Clamp clock offset and guard against `NaN`.
- **P2-4 (Threshold Retry Path):** Ensure `retryConnection()` re-invokes `loadThresholds()` when `thresholdError` exists.
- **P2-5 (In-flight Poll Cancellation):** Abort pending poll controllers to prevent race conditions on manual retries.
- **P2-6 (Hero Copy for All Severities):** Define canonical headlines and sublines for `threat`, `suspicious`, and `safe` in the reducer.

---

## 3. Consolidated Ranked Findings & Accept/Reject Proposals

| ID | Persona | Severity | Finding Summary | Proposed Action & Rationale |
| :--- | :--- | :--- | :--- | :--- |
| **P1-1** | Both | **P1 Blocker** | Fixed 2023 fixture timestamps cause background sweeper to immediately terminate replayed threat alerts in 2026, falsely reverting hero to "safe". | **ACCEPT.** In `dev/replay.ts`, dynamically re-base fixture timestamps to current wall-clock epoch (`(Date.now() / 1000) - offset`) before dispatching to `/predict`. In sweeper, check elapsed client time `nowMs - alert.last_seen_client_ms >= 60_000`. |
| **P1-2** | Design | **P1 Blocker** | 100-alert cap is bypassed during multi-source scans because it only ran in the 5s sweeper and only evicted `Ended` alerts. | **ACCEPT.** Enforce 100-alert cap synchronously inside `telemetryReducer` on `INGEST_FLOW_BATCH`. Evict `Ended` alerts first (oldest first); if all are `Ongoing`, evict oldest alerts with lowest peak risk. |
| **P1-3** | Design | **P1 Blocker** | `alert.destination_ips` is unbounded, leaking memory during horizontal port scans. | **ACCEPT.** Cap `destination_ips` array at 50 unique IPs per alert and maintain scalar `destination_count: number` for true cardinality. |
| **P1-4** | Design | **P1 Blocker** | HeroStatus derivation falls through `if/else` chain when `model_readiness === false` or `status === 'degraded'`. | **ACCEPT.** Add explicit check: if `!health || health.status !== 'healthy' || !health.model_readiness`, force `heroStatus = 'disconnected'` with headline `"Detection engine degraded"`. |
| **P1-5** | Reader | **P1 Blocker** | `FlowInputRecord`, `PredictionResponse`, and `BatchPredictResponse` are backend types missing from frontend type contracts. | **ACCEPT.** Add explicit TypeScript interfaces in `frontend/src/types/index.ts` matching backend `src/service/schemas.py`. |
| **P1-6** | Reader | **P1 Blocker** | CONCEPTS.md Section 7.1 said "classify as Suspicious by default", contradicting PLAN.md's strict non-classification. | **ACCEPT.** Explicitly document in PLAN.md and CONCEPTS.md that the strict non-classification rule supersedes early drafts to honor "No Invented Facts". |
| **P2-1** | Design | **P2 Recommendation** | `correlateFlows` checked 15m duration but not inter-flow gaps ($> 60\text{s}$) when merging flows from the same `src_ip`. | **ACCEPT.** If `(flow.timestamp - existing.last_seen_server_ts) >= 60 || (flow.timestamp - existing.first_seen_server_ts) >= 900`, transition existing alert to `Ended` and start a new `Ongoing` alert. |
| **P2-2** | Design | **P2 Recommendation** | `TelemetryContextValue` interface missing, leaving replay dispatch mechanism undefined. | **ACCEPT.** Explicitly specify `TelemetryContextValue` containing `state`, `ingestFlows`, `retryConnection`, `toggleDemoMode`, and `triggerDevReplay`. |
| **P2-3** | Both | **P2 Recommendation** | Network transit latency and `Date.parse(health.timestamp)` returning `NaN` can corrupt clock offset. | **ACCEPT.** Guard against `NaN` (fallback to 0) and subtract half round-trip latency. |
| **P2-4** | Design | **P2 Recommendation** | `retryConnection()` retried `/health` polling but never retried `loadThresholds()`. | **ACCEPT.** If `state.thresholdError !== null`, `retryConnection()` re-invokes `loadThresholds()`. |
| **P2-5** | Design | **P2 Recommendation** | In-flight poll requests not aborted on manual retry, causing race conditions. | **ACCEPT.** Store active `AbortController` in a ref; abort pending poll before dispatching manual retry. |
| **P2-6** | Both | **P2 Recommendation** | Reducer only specified headline/subline for error and idle; missing for threat, suspicious, and safe. | **ACCEPT.** Reducer derives standard headline/subline for all statuses per `design/DESIGN.md`. |
| **P2-7** | Reader | **P2 Recommendation** | Add `frontend/src/dev/replay.ts` to plan frontmatter `files_modified` and `artifacts`. | **ACCEPT.** Add to frontmatter. |
| **P3-1** | Design | **P3 Nitpick** | `aria-live` on visual `<section>` causes auditory spam when idle minutes counter increments. | **ACCEPT.** Use a dedicated visually-hidden announcement container (`<div className="sr-only" aria-live="...">`) that updates strictly upon `heroStatus` transitions. |
| **P3-2** | Both | **P3 Nitpick** | Windows `\r\n` line endings could cause byte comparison drift in `check_fixture_integrity.mjs`. | **ACCEPT.** Use explicit `newline='\n'` in `generate_sample_flows.py`. |
| **P3-3** | Design | **P3 Nitpick** | `Array.sort` on `recentLatencies` fragile if `NaN` exists; index $k < 0$ if array is empty. | **ACCEPT.** Filter `Number.isFinite` before sorting; return `null` if count is 0. |
| **P3-4** | Reader | **P3 Nitpick** | Register `check:fixture` and `check:assets` in `frontend/package.json`. | **ACCEPT.** Include in Task 13-03-01. |

