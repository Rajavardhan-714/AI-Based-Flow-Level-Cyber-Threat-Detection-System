# Concepts Brief: Plan 13-03 — Frontend Data Layer

* **Author:** Rajavardhan Reddy & Elephant-Goldfish Review System
* **Date:** 2026-11-15
* **Target Milestone:** Phase 13 (Sentinel UI)
* **Status:** Approved (Incorporating User Decisions)

---

## 1. Approved Architectural Model: Option A (Client-Side Replay & Demo Mode)

Per user ratification, **Option A** is the approved architecture for Phase 13.

| Dimension | Option A (Approved) | Option B (Rejected) | Option C (Deferred to M14) |
| :--- | :--- | :--- | :--- |
| **What it is** | `ApiSource` connects to `GET /health` (engine liveness authority). Dev replay utility sends batches of schema-compliant flows to HTTP `POST /predict`. Demo Mode (`MockSource`) drives offline simulation. | Browser tab runs background loop synthesizing raw network packets. | Backend FastAPI service adds autonomous packet sniffer / log tailer worker broadcasting scored flows over WebSocket. |
| **What Live Monitor shows in real use** | When engine runs without traffic: displays neutral `"Ready and waiting for traffic"`. When replay runs: displays scored flows with persistent badge `"Replay: simulated data"`. When demo mode runs: displays badge `"Demo Mode: simulated data"`. | Shows synthetic traffic as if real. | Shows genuine host network interface telemetry. |
| **Backend changes** | **Zero.** Strictly adheres to Milestone 13 backend freeze. | **Zero.** | **Substantial.** Breaks Milestone 13 frontend-only constraint. |
| **Decision** | **APPROVED.** | **REJECTED.** Violates browser security boundaries and architecture. | **DEFERRED to Milestone 14** as a dedicated future requirement. |

### Enforced Option A UI Invariants
1. **Never Imply Live Monitoring When Silent:**
   - Remove `"Network Status: Watching live traffic"` from the top bar of all screens in `design/DESIGN.md`. Top bar displays data-driven status: `"Engine: Connected"` / `"Engine: Disconnected"` / `"Engine: Loading"`.
   - Remove `"Watching network traffic"` hero copy.
   - Idle hero copy is strictly data-driven:
     - Headline: `"Ready and waiting for traffic"`
     - Subline: `"The detection engine is running. No traffic has been sent to it yet."` (uses `"yet"` when 0 flows have ever arrived; uses `"in the last N minutes"` only after flows were previously scored).
2. **Persistent Simulation Labels:**
   - Dev Replay: Displays persistent amber label `"Replay: simulated data"`.
   - Demo Mode: Displays persistent amber label `"Demo Mode: simulated data"` (with top banner).
3. **No WebSocket Client in Phase 13:**
   - Investigation proved `/stream` has no heartbeat, no request correlation IDs, and no autonomous push feed.
   - Building a `/stream` client in 13-03 is **dropped**. All telemetry ingestion in 13-03 uses `POST /predict` (replay) and `GET /health` (liveness). WebSocket client is deferred to Milestone 14 alongside backend push feeds.

---

## 2. HeroStatus Additive Specification

Per user decision, **ONLY `"idle"`** is added. `"feed_down"` is **DROPPED** (no push feed exists to be down).

### Status Hierarchy & Transition Rules
- `"safe"` is **strictly forbidden** unless:
  1. Engine is healthy (`health.status === "healthy"` AND `model_readiness === true`), **AND**
  2. Flows were scored within the last $M$ minutes (default: $M = 5$), **AND**
  3. There are zero active `Suspicious` or `Threat` alerts.
- If engine is healthy but zero flows have been scored in the last $M$ minutes: status is `"idle"`.
- If engine is unreachable or `/health` fails 3 times: status is `"disconnected"`.
- If engine is initializing: status is `"loading"`.
- If active alerts exist: status is `"threat"` (if any threat alert is ongoing) or `"suspicious"` (if suspicious alerts exist but no threats).

### Additive Specification Details

#### A. Type Contract ([`frontend/src/types/index.ts`](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/frontend/src/types/index.ts#L12))
```typescript
// Existing: export type HeroStatus = 'safe' | 'suspicious' | 'threat' | 'disconnected' | 'loading';
export type HeroStatus =
  | 'safe'
  | 'suspicious'
  | 'threat'
  | 'disconnected'
  | 'loading'
  | 'idle';
```

#### B. Component Presentation ([`frontend/src/components/StatusHero.tsx`](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/frontend/src/components/StatusHero.tsx))
- **`status === "idle"`**:
  - Border edge: `border-hairline` (neutral slate `border-[var(--color-border-hairline)]`, no green/amber/red accent).
  - Icon: `Activity` from `lucide-react` (strokeWidth 1.5, `text-ink-muted`). Verified available in installed `lucide-react@0.460.0`. No `ShieldCheck` icon.
  - Headline: `"Ready and waiting for traffic"`.
  - Subline: `"The detection engine is running. No traffic has been sent to it yet."` (or `"The detection engine is running. No traffic seen in the last {N} minutes."` if flows were previously seen).
  - Invariant guard: If `status === "idle"`, any headline claiming `"looks safe"` is overridden to `"Ready and waiting for traffic"`.
- **Accessibility (`aria-live`) (P2-1)**:
  - The visible hero card carries **no** `aria-live` attribute to eliminate duplicate announcements and prevent periodic idle-minute subline re-renders from speaking.
  - Sibling `<div className="sr-only" aria-live={status === 'threat' || status === 'disconnected' ? 'assertive' : 'polite'} aria-atomic="true" />` announcement region immediately follows the hero card and is the **sole** live region.
  - Fires only when the `(heroStatus, disconnectedReason)` pair changes, never on idle-minute subline ticks.

#### C. Disconnected Failure Modes & Reason Codes (Decision 1)
`heroStatus = "disconnected"` is shared by three failure modes, distinguished by `disconnectedReason`:

| `disconnectedReason` | Hero Headline | Hero Subline | Top Bar Text | Retry Behavior |
| :--- | :--- | :--- | :--- | :--- |
| `unreachable` | "Can't reach the detection engine" | "Check that the service is running, then try again." | "Engine: Disconnected" | Abort in-flight, re-poll `/health` |
| `degraded` | "Detection engine degraded" | "The engine is reachable but ML models are not ready to score traffic." | "Engine: Degraded" | Abort in-flight, re-poll `/health` |
| `thresholds_unavailable` | "Classification thresholds unavailable" | "Threshold calibration data is missing or corrupted. Ingestion paused until configuration is restored." | "Engine: Connected" | Abort in-flight, reload thresholds + re-poll `/health` |

#### D. Component Tests ([`frontend/src/components/StatusHero.test.tsx`](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/frontend/src/components/StatusHero.test.tsx))
- Test: renders `idle` state with neutral hairline border, `Activity` icon, no `ShieldCheck`, and `"Ready and waiting for traffic"` headline.
- Test: enforces `"looks safe"` safety guard when status is `idle`.
- Test (P2-1): asserts exactly one live region exists on the sr-only element (visible hero card has no aria-live); `aria-live` is `polite` on idle/safe/suspicious, and `assertive` on threat/disconnected; fires only on status changes, not on idle-minute ticks.

#### E. Design System Updates ([`design/DESIGN.md`](file:///c:/Users/rajavardhan%20reddy/Documents/Software%20Project/design/DESIGN.md))
- Under **Components > StatusHero**: Document `"idle"` variant as the neutral state when telemetry is quiescent. Document `disconnected` reason codes table. Update aria-live specification to dedicated sr-only live region.
- Under **Top Navigation / Shell**: Replace hardcoded `"Network Status: Watching live traffic"` with data-driven engine status indicators derived via `formatEngineStatus(connection, disconnectedReason)`.

---

## 3. Transport & Connection State Machine

### Authority & Protocol
- **Liveness Authority:** Periodic polling of `GET /health`.
  - **Cadence:** 5.0 seconds.
  - **Timeout:** 2.5 seconds per request (via `AbortController`).
  - **HTTP 503 Degraded Handling (P1-3):** Per `src/service/routes.py:89–93`, the engine returns HTTP 503 when reachable but ML models are not ready, with `HealthResponse` in `response.json().detail`. `fetchHealth` validates `body.detail` fields (`status`, `model_readiness`, `models_loaded`, `uptime_seconds`, `timestamp`); if valid, returns it as `EngineHealth` (driving `disconnectedReason = 'degraded'`). Any unparseable body, non-503 HTTP error, timeout, or network exception throws, driving `disconnectedReason = 'unreachable'`.
  - **Failure Threshold:** 3 consecutive missed or error responses transition connection state to `disconnected`.
  - **Recovery:** 1 successful response immediately restores connection state to `connected`.
- **Connection States:** Exactly 3 states:
  1. `loading`: Initial mount while first `/health` request is pending.
  2. `connected`: `/health` returned HTTP 200 with `status: "healthy"` and `model_readiness: true`.
  3. `disconnected`: 3 consecutive `/health` poll failures, network timeout, or HTTP error (reason distinguished by `disconnectedReason`: `'unreachable'` | `'degraded'` | `'thresholds_unavailable'`).
- **Connect Screen Presentation:**
  - Live status chip: Dynamically rendered based on `/health` via `formatEngineStatus(connection, disconnectedReason)`. Never hardcoded.
  - Stream endpoint display: Displays `/stream` URL as static, copyable text with documentation explaining external client ingestion format.

---

## 4. Test Data Fixture & Feeder (`sample_flows.json`)

### Benchmark Verification Finding
- Direct inspection of `reports/benchmarks/evasion_hardening_benchmark.json` confirmed it contains only aggregate evaluation metrics (`Precision`, `Recall`, `F1`, `PR-AUC`), containing **zero** raw flow rows or 77-feature vectors.
- Therefore, a dedicated test flow fixture is required.

### Deterministic Generator Script
- **Script Path:** `scripts/generate_sample_flows.py` (committed in root).
- **Output Destination:** `frontend/src/dev/fixtures/sample_flows.json`.
- **Contents:** Exactly 20 schema-compliant flow records adhering to `FlowInputRecord`:
  - 15 Benign flows (representing standard DNS, HTTPS, NTP traffic).
  - 5 Adversarial / Threat flows (triggering elevated risk scores).
  - All IP addresses strictly use RFC 5737 `TEST-NET-2` documentation range (`198.51.100.0/24`).
- **Dev-Only Boundary:**
  - `sample_flows.json` is imported strictly inside dev-only code using `import.meta.env.DEV`.
  - Production build verification check (`npm run build`) verifies that `dist/` contains zero references to `sample_flows.json` or fixture mock generators.
- **Requirement Amendment:** Propose amendment to Milestone 13's "only new Python file" constraint to permit `scripts/generate_sample_flows.py` as an approved offline dev tooling artifact.

---

## 5. "No Invented Facts" Field Provenance & Schema Mapping

The UI must never invent narrative claims, mock hostnames, or unsupported protocol details.

| UI Column / Field | Source of Truth | Transformation / Display Rule |
| :--- | :--- | :--- |
| **Time** | API `timestamp` (float epoch seconds) | Format as `HH:mm:ss` local time. Relative elapsed time formatted with `clockOffsetMs`. |
| **Source** | API `src_ip:src_port` | Direct string concatenation (e.g. `198.51.100.14:52410`). |
| **Destination** | API `dst_ip:dst_port` | Direct string concatenation (e.g. `198.51.100.1:443`). |
| **Protocol** | API `protocol` (integer) | Deterministic IANA lookup table: `6 -> "TCP"`, `17 -> "UDP"`, `1 -> "ICMP"`. All others format as `"IP {n}"`. |
| **Plain Meaning** | Derived objective fact | For live flows, format strictly as objective derived fact: `"{Protocol} port {dst_port} flow"`. Invented narrative strings (e.g. `"Suspected Cobalt Strike beacon"`) are strictly forbidden unless flow comes from sample fixture explicitly labelled `"Sample data"`. |
| **Status** | API `fused_risk` vs thresholds | `fused_risk >= decision_threshold` -> **Threat**;<br>`fused_risk >= suspicious_lower_bound` -> **Suspicious**;<br>otherwise -> **Safe**. |
| **Action** | Status-driven | Threat -> `"Investigate"`; Suspicious -> `"Review"`; Safe -> `"Inspect"`. |

---

## 6. Time Synchronization & Clock Model

### Server Clock Offset (P3-1)
- On every successful `GET /health` response, compute:
  $$\text{rawOffset} = \text{Date.now()} - \text{Date.parse}(health.\text{timestamp})$$
  $$\text{clockOffsetMs} = \text{Number.isFinite}(\text{rawOffset}) ? \max(-300000, \min(300000, \text{rawOffset})) : 0$$
- Clamped strictly to $\pm 300\,\text{s}$ to protect against clock desynchronization or NTP spikes; unparseable timestamps safely fall back to 0.

### Clock Usage Assignment
1. **Alert 60-Second Inactivity Window:** Evaluated using flow timestamps (server epoch normalized: `flow.timestamp * 1000`).
2. **Alert 15-Minute Duration Ceiling:** Evaluated using flow timestamps (`last_flow.timestamp - first_flow.timestamp >= 900`).
3. **5-Second Alert Background Sweeper (P2-4):** Evaluates client elapsed time on `last_seen_client_ms`: `nowMs - alert.last_seen_client_ms >= 60_000` transitions status to `'Ended'`.
4. **Hero Idle Check ("last $M$ minutes"):** Evaluates client elapsed time: `(Date.now() - lastFlowReceivedClientMs) >= M * 60_000`.
5. **Rolling p95 Latency:** Operates purely on array of `latency_ms` floats; independent of any clock.

---

## 7. Explicit Decision Invariants

1. **Threshold Calibration Failure (FAIL CLOSED):**
   - Frontend attempts to load `/data/threshold_calibration.json` on startup.
   - If missing, unparseable, or missing required keys (`decision_threshold`, `suspicious_lower_bound`):
     - System enters **FAIL CLOSED** state with `disconnectedReason = 'thresholds_unavailable'`.
     - Hero status is forced to `"disconnected"`, headline: `"Classification thresholds unavailable"`, subline: `"Threshold calibration data is missing or corrupted. Ingestion paused until configuration is restored."`; **never `"safe"`**.
     - Top bar tells the truth: if the detection engine `/health` is reachable and healthy, it displays `"Engine: Connected"` (hero explains the classification problem).
     - Strict non-classification: `correlateFlows` does NOT classify any flow as suspicious or anything else (`severity: undefined`). Zero alerts created; existing alerts untouched.
     - Retry button behavior: aborts in-flight request, re-invokes `loadThresholds()` AND re-polls `/health`.
     > SUPERSEDED (Historical Concept): "All flows classified as 'Suspicious' by default to prevent silent uninspected traffic."
     > *Rationale for supersession:* Inventing "Suspicious" verdicts without validated thresholds violates the strict "No Invented Facts" principle. The approved fail-closed contract halts classification entirely, creates zero alerts, and visually alerts the user via the hero status card.
2. **Explicit Demo Mode:**
   - Activated via `VITE_DEMO_MODE=true` environment variable or explicit toggle switch in navigation bar.
   - When active, displays persistent, sticky top banner: `"Demo Mode: simulated data"`.
   - Never activates silently on connection failure or timeout.
3. **Rolling p95 Window:**
   - Window size: exactly the **last 100 scored flows** (`samples.slice(-100)`).
   - Calculation: Nearest-rank index $\lceil 0.95 \times N \rceil$ on sorted latencies (filtering finite non-negative numbers).
   - Display: When $N < 10$, display `"Calibrating (N/100)"`.
4. **Volume & Performance Limits:**
   - Micro-batching: Inbound scored flows buffered for 100ms before dispatching state reducer to prevent React rendering thrash.
   - Traffic Table Cap: Max 500 rows retained in memory (oldest trimmed).
   - Alert Store Cap & Priority Eviction (P2-3): Max 100 alerts retained in memory via pure `evictAlerts` helper. Evicts `Ended` alerts oldest first, then `Ongoing` lowest risk. Ongoing `threat` alerts are never evicted while lower-severity Ongoing alerts exist. Total evictions tracked in `state.evicted_alert_count` and surfaced in hero subline as `" (${evicted_alert_count} older alert(s) not shown)"`.
