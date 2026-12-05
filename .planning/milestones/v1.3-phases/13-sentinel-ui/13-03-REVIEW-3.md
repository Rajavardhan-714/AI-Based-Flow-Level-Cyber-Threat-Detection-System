# Review 3: Targeted Re-Review of Amended Plan 13-03

**Date:** 2026-11-15  
**Reviewers:**
- `egm-comprehension` (Comprehension Auditor Reviewer)
- `egm-design` (Hostile Design Critic Reviewer)  
**Scope:** Re-review of the 7 amended mechanisms in `.planning/phases/13-sentinel-ui/13-03-PLAN.md`:
1. Alert-cap eviction priority & counts (`evicted_alert_count`)
2. Disconnected reason codes & top bar truth rules
3. `StatusHero` sr-only visually-hidden announcement region
4. Client clock offset clamping (`[-300s, +300s]` + NaN fallback)
5. Out-of-order batch sorting
6. Replay timestamp rebasing (`isSample: true`, `max_length = 1000`)
7. Explicit `TelemetryContextValue` interface contract

---

## Executive Summary

The targeted re-review produced **3 P1 Blockers**, **3 P2 Majors**, and **2 P3 Nits**. Per project protocol, **execution has stopped and no code or plan fixes have been applied**. The findings are reported below with concrete evidence and recommended accept/reject proposals for user approval.

---

## Review Findings Ranked by Severity

### P1 — Blockers (Action Required Before Execution)

#### P1-1: `TelemetryState` TypeScript interface in Task 13-03-04 omits `disconnectedReason` and `evicted_alert_count`
- **Flagged by:** Both `egm-comprehension` (Finding 1) and `egm-design` (Finding 1)
- **Affected File & Lines:** `13-03-PLAN.md` (Task 13-03-04, lines 406–423) vs Must-haves #56, #59 and Decision 1 (line 121)
- **Evidence:**
  Must-have 56 mandates that `disconnectedReason` is added to `TelemetryState`, and Must-have 59 mandates `evicted_alert_count`. However, the explicit TypeScript interface block in Task 13-03-04:
  ```typescript
  export interface TelemetryState {
    connection: ConnectionState;
    health: EngineHealth | null;
    clockOffsetMs: number;
    thresholds: ThresholdConfig | null;
    thresholdError: string | null;
    flows: FlowRecord[];
    alerts: Alert[];
    p95LatencyMs: number | null;
    recentLatencies: number[];
    lastFlowReceivedClientMs: number | null;
    isDemoMode: boolean;
    isReplaying: boolean;
    heroStatus: HeroStatus;
    heroHeadline?: string;
    heroSubline?: string;
  }
  ```
  completely omits both properties. Implementing this contract directly will result in TypeScript compilation errors when reducer actions reference `state.disconnectedReason` or `state.evicted_alert_count`.
- **Proposal:** **ACCEPT.** Add `disconnectedReason: 'unreachable' | 'degraded' | 'thresholds_unavailable' | null;` and `evicted_alert_count: number;` directly to the `TelemetryState` interface in Task 13-03-04.

---

#### P1-2: `formatEngineStatus` signature mismatch breaks the Top Bar Truth Rule
- **Flagged by:** Both `egm-comprehension` (Finding 2) and `egm-design` (Finding 2)
- **Affected File & Lines:** `13-03-PLAN.md` (Task 13-03-02, lines 287–288) vs Must-have #56 and `design/DESIGN.md` (lines 198–204)
- **Evidence:**
  Must-have 56 mandates: *"formatEngineStatus uses the reason to emit 'Engine: Connected' (not 'Disconnected') for thresholds_unavailable."*
  And `design/DESIGN.md` specifies `"Engine: Degraded"` for degraded, `"Engine: Connected"` for thresholds_unavailable, and `"Engine: Disconnected"` for unreachable.
  However, in Task 13-03-02, `formatEngineStatus` is documented with:
  ```typescript
  formatEngineStatus(connection: ConnectionState): string
  ```
  `ConnectionState` only has `'loading' | 'connected' | 'disconnected'` and has no access to the reason code. It cannot emit `"Engine: Degraded"` or conditionally emit `"Engine: Connected"` when `connection === 'disconnected'` due to `thresholds_unavailable`.
- **Proposal:** **ACCEPT.** Update the specification in Task 13-03-02 to:
  ```typescript
  formatEngineStatus(connection: ConnectionState, reason?: DisconnectedReason | null): string
  ```
  Rules:
  - If `connection === 'loading'`: `"Engine: Loading"`.
  - If `connection === 'connected'`: `"Engine: Connected"`.
  - If `connection === 'disconnected'`:
    - If `reason === 'thresholds_unavailable'`: `"Engine: Connected"`.
    - If `reason === 'degraded'`: `"Engine: Degraded"`.
    - Otherwise (`reason === 'unreachable'` or undefined): `"Engine: Disconnected"`.

---

#### P1-3: Backend HTTP 503 masking in `fetchHealth` prevents `'degraded'` state detection
- **Flagged by:** `egm-design` (Finding 3)
- **Affected File & Lines:** `src/service/routes.py:89–93` vs `13-03-PLAN.md` (Task 13-03-03, line 354)
- **Evidence:**
  In `src/service/routes.py:89–93`:
  ```python
  if not overall_healthy:
      raise HTTPException(
          status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
          detail=resp.model_dump(),
      )
  ```
  When the FastAPI service is reachable but ML models are not ready, `/health` responds with **HTTP 503**, embedding `HealthResponse` inside `response.json().detail`.
  Standard `fetch` wrappers that check `if (!res.ok) throw ...` will treat HTTP 503 as a network/server failure and transition to `unreachable`, completely bypassing `degraded` detection.
- **Proposal:** **ACCEPT.** Specify in Task 13-03-03 that `fetchHealth` handles HTTP 503:
  If `res.status === 503`, parse JSON: if `body.detail?.status === 'degraded'` (or `body.detail` has valid `HealthResponse` shape), return `body.detail as EngineHealth`. For all other non-OK statuses or network exceptions, throw.

---

### P2 — Majors (Architectural & Behavioral Refinements)

#### P2-1: Dual `aria-live` on hero card and sr-only sibling creates duplicate speech & idle tick announcements
- **Flagged by:** Both `egm-comprehension` (Finding 5) and `egm-design` (Finding 4)
- **Affected File & Lines:** `13-03-PLAN.md` (Task 13-03-01, lines 242–243) vs Must-have #62
- **Evidence:**
  Line 242 mandates `aria-live` on the outer card container (`polite` by default, `assertive` on threat/disconnected).
  Line 243 then mandates a sibling `<div className="sr-only" aria-live="polite" aria-atomic="true" />` for announcements.
  If the hero card itself retains `aria-live`, any minute-counter tick that re-renders the visible subline will trigger screen reader announcements, defeating Amendment 2c. Additionally, status transitions would announce twice.
- **Proposal:** **ACCEPT.** Remove `aria-live` from the visible hero card container entirely. The sibling `<div className="sr-only" ... />` is the sole live region, dynamically escalating:
  `aria-live={status === 'threat' || status === 'disconnected' ? 'assertive' : 'polite'}`.
  Update text only when `heroStatus !== prevHeroStatusRef.current`.

---

#### P2-2: In-place `newFlows.sort(...)` mutates action payload and violates reducer purity
- **Flagged by:** `egm-design` (Finding 5)
- **Affected File & Lines:** `13-03-PLAN.md` (Task 13-03-02, line 303)
- **Evidence:**
  `newFlows.sort((a, b) => a.timestamp - b.timestamp)` mutates the array in place. Since `newFlows` is passed directly from `action.flows`, this violates React reducer purity and causes bugs under React Strict Mode double-invocations.
- **Proposal:** **ACCEPT.** Specify a shallow clone before sorting:
  `const sortedFlows = [...newFlows].sort((a, b) => a.timestamp - b.timestamp);`.

---

#### P2-3: Alert cap eviction execution location and helper boundary
- **Flagged by:** Both `egm-comprehension` (Finding 4) and `egm-design` (Finding 6)
- **Affected File & Lines:** `13-03-PLAN.md` (Task 13-03-02, lines 331–334; Task 13-03-04, lines 428, 432–454)
- **Evidence:**
  The eviction priority algorithm is written under `sweepExpiredAlerts` in Task 13-03-02, but line 334 notes it runs synchronously in the reducer during `INGEST_FLOW_BATCH`. Because `alertCorrelation.ts` is a pure stateless service, it cannot directly modify `state.evicted_alert_count`.
- **Proposal:** **ACCEPT.** In `alertCorrelation.ts`, export a pure helper:
  `export function evictAlerts(alerts: Alert[], cap = 100): { alerts: Alert[]; evictedCount: number }`.
  Task 13-03-04's `INGEST_FLOW_BATCH` calls `evictAlerts(updatedAlerts, 100)`, stores the returned alerts, and increments `state.evicted_alert_count += evictedCount`.
  Clarify that when `state.evicted_alert_count > 0`, `heroSubline` appends `" (${evicted_alert_count} older alert${evicted_alert_count > 1 ? 's' : ''} not shown)"` to the derived subline.

---

### P3 — Nits (Precision & Defensive Coding)

#### P3-1: JavaScript `NaN` clamping trap in clock offset calculation
- **Flagged by:** `egm-design` (Finding 7)
- **Evidence:** `Math.min(300_000, NaN)` returns `NaN`. If clamped before checking `Number.isFinite`, the result remains `NaN`.
- **Proposal:** **ACCEPT.** Explicitly specify:
  ```typescript
  const rawOffset = Date.now() - Date.parse(health.timestamp);
  const clockOffsetMs = Number.isFinite(rawOffset) ? Math.max(-300_000, Math.min(300_000, rawOffset)) : 0;
  ```

#### P3-2: Replay fixture in-memory mutation
- **Flagged by:** `egm-design` (Finding 8)
- **Evidence:** `flow.timestamp = ...` mutates the dynamically imported JSON module in place across repeated replay runs.
- **Proposal:** **ACCEPT.** Specify shallow cloning: `const rebasedFlows = fixtureFlows.map((flow, idx) => ({ ...flow, timestamp: ... }));`.

---

## Verdict & Next Step

**Verdict:** 3 Blockers (P1), 3 Majors (P2), 2 Nits (P3).  
**Protocol Action:** Stopped immediately. All findings documented for user review. No changes made to `13-03-PLAN.md` or code files.

