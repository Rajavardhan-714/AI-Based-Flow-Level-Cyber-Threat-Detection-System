# Milestone v1.3 Requirements: Sentinel AI Mist & Plum Web Frontend

**Status:** 📋 ACTIVE — Scoped 2026-11-09  
**Milestone:** v1.3  
**Core Value:** Build a calm, plain-language network threat intelligence web dashboard for non-experts adhering strictly to the Google Stitch Mist & Plum design system (`design/DESIGN.md`), consuming live streaming telemetry from the v1.2 FastAPI service without backend modifications, and maintaining no invented facts.

---

## Requirements

### Pillar 1: Scaffolding, Design Tokens & Shared Component Library

- [ ] **UI-01**: Scaffold top-level `frontend/` application using Vite, React 18+, TypeScript, and Tailwind CSS v3.4.x (with PostCSS and Autoprefixer). Configure Tailwind design tokens matching `design/DESIGN.md` (Mist `#EEF2F4`, Plum `#6E2E63`, Safe `#1F7A5A`, Suspicious `#9A5B00`, Threat `#C4281C`, Manrope, Geist, and Geist Mono). Author automated WCAG 2.x color contrast verification script at `frontend/scripts/audit_contrast.js` verifying all text and data color pairs meet $\ge 4.5:1$ ($\ge 3:1$ for large text/data lines).
  - _Verification: `npm run build` succeeds; contrast script reports pass for all token combinations._

- [ ] **UI-02**: Implement the shared atomic component library adhering strictly to the 10 primitives in `design/DESIGN.md`: `StatusHero` (85% opacity allowed, soft mist, plain-language status), `StatusChip` (Safe, Suspicious, Threat with color-blind accessible icons and distinct shapes), `Gauge` (response speed only: `latency_ms` vs 50 ms target, radial fill = $\text{value} / 50$), `ActionRow` (contextual action triggers with disabled/demo states), `TrafficTable` (high-density flow/alert table with sorting on Time and Status only, and detail triggers), `InfoPopover` (plain-language metric explainers), `AlertSheet` (sliding bottom-sheet modal with backdrop blur), `Chart` (Model Health accuracy-vs-disguise-strength curve only: plum primary line vs dashed gray baseline), `Button` (44px touch targets, plum `#6E2E63`), and `Card` (double bezel: subtle outer stroke + hairline border).
  - _Acceptance: Severity is conveyed by icon shape, fill weight, and word, never color alone. The StatusHero state follows the WORST active alert (Threat, then Suspicious, then none). Zero backdrop blur on standard cards._
  - _Verification: Component test suite validates each primitive renders cleanly in isolation with $\ge 44\text{ px}$ hit targets._

---

### Pillar 2: Telemetry Data Adapters, Alert Correlation & Screen Implementations

- [ ] **UI-03**: Implement telemetry data adapters (`ApiSource` and `MockSource`) and 60s/15m `src_ip` alert correlation engine. `ApiSource` connects to `GET /health` (polling liveness authority at 5s cadence) and `POST /predict` (batch dev replay). (Note: implementation of a WebSocket `/stream` client is deferred to Milestone 14 because codebase inspection verified `/stream` contains no heartbeat, no request correlation IDs, and no autonomous push feed). The correlation engine aggregates flows with $\text{fused\_risk} \ge \text{suspicious\_lower\_bound}$ (dynamically read from `threshold_calibration.json`) by `src_ip` within a 60-second sliding inactivity window (max 15-minute alert duration). Alert status is Ongoing (flagged flow observed within the last 60 s) or Ended (inactivity $> 60\text{ s}$ or 15-minute duration reached). Each alert lists its destination IPs and flow count. The StatusHero and Alerts inbox count alerts, not raw flows. A code comment documents that responder flows (server as `src_ip`) may split an incident (known limitation). Enforce the **Disconnected & Simulated Safety Invariant**: "safe" (`"Your network looks safe"`) strictly requires a healthy engine AND at least one non-simulated flow (`isSample !== true`) scored within the last 5 minutes AND zero active Suspicious/Threat alerts. Flows from dev replay or Demo Mode (`isSample === true`) must **never** produce `"Your network looks safe"`. When only simulated flows exist and no alerts are active, the hero stays neutral (idle: `"Ready and waiting for traffic"` with `"Replay finished: simulated data only."` or `"The detection engine is running. No live traffic has been sent to it yet."`). When simulated alerts exist, the hero shows the threat/suspicious state with the replay label `"Replay: simulated network data from a research dataset"` ALWAYS visible next to the hero. State plainly: until a live traffic feed exists, the Live Monitor cannot say `"Your network looks safe"`. When the detection engine is unreachable and Demo Mode is off, the StatusHero must display `"Can't reach the detection engine"` with a Retry button; it must **never** claim `"Your network looks safe"` without live data. `MockSource` is restricted exclusively behind an explicit, persistent Demo Mode banner. Enforce **No Invented Facts**: display IP addresses without synthetic hostnames; display `"Unusual traffic detected"` with real scores rather than unverified attack categories; display `"Likely encrypted (based on port 443)"` or hide the chip; label attribution bars and recommendation cards as `[Sample data]`. Connect stream chip displays `"Engine reachable"` / `"Engine unreachable"` (reflecting polling health; no stream client exists).
  - _Verification: Unit tests assert alert grouping logic, threshold boundaries, disconnected fallback state invariant, and no-invented-facts rules._

- [ ] **UI-04**: Implement the 7 primary dashboard screens from `design/stitch/`: (1) `LiveMonitorDesktop`, (2) `LiveMonitorMobile`, (3) `AlertsInboxDesktop`, (4) `AlertDetailDesktop`, (5) `AlertDetailMobile`, (6) `ModelHealthDesktop`, and (7) `ConnectAndExportDesktop`. Enforce **No Fake Controls**: actions lacking backend endpoints ("Mark as safe", "Block source", "Isolate host") are rendered disabled with an inline tooltip (`"Not connected to your network yet"`), or enabled only when Demo Mode is explicitly active. "Send to security tools" copies real CEF/JSON from `/predict`.
  - _Acceptance: The StatusHero state follows the WORST active alert (Threat, then Suspicious, then none). Every alert and traffic list sorts Threat first, then Suspicious, then Safe. Alert Detail content with no API source (route chips such as "Server identity not verified" or "Data looks scrambled", signal influence bars, recommended-action cards) must be labelled "Sample data" or omitted. The API's fused_risk is shown as "Risk score 0.xx", never as "detection confidence %" and never as certainty. Plain-language labels adhere strictly to design/DESIGN.md (Plain-Language Rules and Voice & Microcopy sections), using threat wording "flagged as a likely threat (risk score …)" with no unsupported guarantees such as "zero breaches". Every on-screen figure is either from the API, from a saved benchmark file with its source path shown, or labelled "Sample data"._
  - _Verification: All 7 screens render cleanly on desktop ($1440\times900$) and mobile ($375\times812$) with live and demo data._

---

### Pillar 3: Accessibility, Visual Regression & Benchmark Packaging

- [ ] **UI-05**: Implement motion hardening and accessibility compliance: (1) "Status Settle" animation fires **once** on threat status transition and immediately settles into resting state (zero infinite pulsing or looping distraction); (2) support `@media (prefers-reduced-motion: reduce)`, `@media (prefers-contrast: more)`, and `@media (prefers-reduced-transparency: reduce)`; (3) high-contrast visible focus rings (`focus-visible: ring-2 ring-[#6E2E63] ring-offset-2`); (4) full keyboard navigation (tabbing order, modal focus trap, Escape key dismissal).
  - _Verification: Automated a11y script verifies media query declarations, focus management, and ARIA attributes._

- [ ] **UI-06**: Execute automated visual regression pixel diff audit comparing rendered screenshots at $1440\text{ px}$ (desktop) and $375\text{ px}$ (mobile) against the reference Stitch `screen.png` files from `design/stitch/`. Document layout alignment, spacing fidelity, and named differences per screen in a structured audit report (reporting differences by name rather than claiming an automatic match).
  - _Verification: Visual audit report published documenting pixel diff findings per screen._

- [ ] **UI-07**: Production build verification, benchmark data packaging script, and single source of truth threshold integration. Create npm script `npm run copy:benchmarks` that copies **only** five approved JSON files (`evasion_hardening_benchmark.json`, `streaming_latency_benchmark.json`, `cross_dataset_generalization_matrix.json`, `aligned_zeroshot_benchmark.json`, and `threshold_calibration.json`) into `frontend/public/data/`. Configure the frontend to read `suspicious_lower_bound` and `decision_threshold` dynamically from `threshold_calibration.json`.
  - _Verification: Production build bundle succeeds; copied JSON files match repository source files byte-for-byte; zero external Python or model files exposed._

---

## Out of Scope (Explicit Exclusions)

- Any modifications to the existing Python backend, ML model artifacts, or FastAPI microservice (`src/service/`). (Approved developer tooling exemption: offline deterministic extractor `scripts/extract_sample_flows.py` emitting `frontend/src/dev/fixtures/sample_flows.json` with 20 RFC 5737 `TEST-NET-2` flow records from real test parquet vectors; a pure Node check `check_fixture_integrity.mjs` confirms fixture SHA-256 equals recorded provenance, and a build check confirms `dist/` excludes the fixture).
- Backend remediation endpoints (actions like blocking firewall rules or isolating hosts are strictly disabled or demo-only)
- Synthetic device naming or heuristic attack categorization (must remain raw IP and "Unusual traffic detected" with real numerical scores)
- Silent fallback to mock data (unreachable engine must trigger disconnected error state)
- Heavy external state management libraries (Zustand/Redux) or animation runtimes (plain React `useReducer` and CSS transitions only)

### Future Backend Improvements (Milestone 14)

- Push feed to the browser (autonomous background packet capture / log parser broadcast worker)
- WebSocket `/stream` server-side heartbeat / ping frames
- Request correlation IDs and sequence tokens on stream messages


