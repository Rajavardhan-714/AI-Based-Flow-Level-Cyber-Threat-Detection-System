# Phase 17 Research: Dashboard Triage & Export UI

**Phase:** 17 — Dashboard Triage & Export UI (milestone v1.4 — Labeled Capture & Training Export)
**Goal (ROADMAP):** "Operator-facing triage controls and a gated training-export download on the existing dashboard, with no new dependencies and no fake controls."
**Requirements:** UI-01, UI-02, UI-03
**UI Contract:** `.planning/phases/17-dashboard-triage-export-ui/17-UI-SPEC.md`
**Researched:** 2026-12-08

---

## Hard Constraints

1. **Zero new `package.json` dependencies.** Native `fetch`, `Blob`, `URL.createObjectURL` / `URL.revokeObjectURL`, and `<a download>` handle CSV download; existing React 18, `lucide-react`, and 10 shared primitives handle UI.
2. **Preserve v1.3 "simulated must never claim safe" invariant.** `deriveHeroStatus` in `frontend/src/context/telemetryReducer.ts` and `displayHero` in `frontend/src/demo/canonical.ts` must remain intact; demo/replay traffic must be visibly marked and never enable training export.
3. **Only approved Tailwind breakpoints (`mobile:`, `tablet:`, `desktop:`, `wide:`) and `design/DESIGN.md` tokens.** Verified by `npm --prefix frontend run check:classes`.
4. **No fake controls.** Every triage and export control calls the real Phase 15/16 endpoints (`GET /capture/stats`, `POST /capture/labels`, `GET /capture/export.csv`) and surfaces success/failure truthfully.

---

## Backend API Surface Consumed

- `GET /capture/stats` -> `CaptureStatusResponse`:
  `{ captured, labeled, unlabeled, eligible, eligible_labeled, per_category: Record<LabelCategory, number>, excluded: { demo, replay } }`
- `POST /capture/labels` -> `LabelApplyResponse` (or 404/422/503):
  Request: `{ flow_ids: string[], label_binary: 0 | 1, label_multiclass: LabelCategory, label_raw?: string, operator_note?: string }`
  Response: `{ applied, applied_flow_ids, unknown_flow_ids, label: { label_binary, label_multiclass, label_raw, labeled_at, label_source: "operator", operator_note } }`
- `GET /capture/export.csv` -> `200 text/csv` (`Content-Disposition: attachment; filename="sentinel_captured_v1_...csv"`) or `409` / `503`.

---

## Architecture & Placement

1. **Types & API Client (`frontend/src/types/index.ts`, `frontend/src/services/api.ts`, `frontend/src/services/captureExport.ts`):**
   - `CANONICAL_LABEL_CATEGORIES` (exact 8-category tuple matching `src/service/capture/labels.py`: `Benign`, `DoS_DDoS`, `Recon_Probe`, `Brute_Force`, `Exploit_Infiltration`, `Botnet`, `Web_Attack`, `Other_Attack`).
   - `CaptureStatus`, `LabelVerdict`, `LabelApplyResult`.
   - `fetchCaptureStats()`, `postAlertLabels()`, and `downloadTrainingCsv()` (fetches `/capture/export.csv`, parses filename from `Content-Disposition` if present, triggers native `Blob` + `<a download>` + `URL.revokeObjectURL`).
2. **Alert Triage State (`frontend/src/types/index.ts`, `frontend/src/context/telemetryReducer.ts`, `frontend/src/context/TelemetryContext.tsx`):**
   - Optional `verdict?: LabelVerdict` on `Alert` (or map `alertVerdicts: Record<string, LabelVerdict>` in `TelemetryState` — storing in `TelemetryState.alertVerdicts` keyed by `alert_id` survives alert list re-correlation cleanly without losing operator labels!).
   - `SET_ALERT_VERDICT` action on `telemetryReducer` + `captureStatus` state (or local hook/context refresh so Connect and Alerts stay in sync).
3. **Connect Screen (`frontend/src/screens/Connect.tsx`):**
   - New "Training capture & export" `Card` showing `captured`, `labeled`, `unlabeled`, `eligible_labeled`, `excluded` (`demo` + `replay`), and `per_category` breakdown.
   - `Training export (CSV)` `Button` (`variant="primary"`): disabled when `isDemoMode || isReplaying || !captureStatus || captureStatus.eligible_labeled === 0 || downloading`, with exact plain-language reason from `17-UI-SPEC.md`.
4. **Alerts & Alert Detail (`frontend/src/components/AlertTriagePanel.tsx`, `frontend/src/screens/Alerts.tsx`, `frontend/src/screens/AlertDetail.tsx`):**
   - Reusable `AlertTriagePanel` component: 8-category selector (`Benign` -> `label_binary: 0`, attack categories -> `label_binary: 1`), optional `operator_note` input, `Save verdict` primary `Button`, `Labeled: <category>` safe pill on success, truthful error banner on failure, and visible `demo · excluded from export` / `replay · excluded from export` badge when any contributing flow has `isSample` or `isDemoMode`/`isReplaying` is active.

---

## Validation Architecture

- **Unit & Component Tests (Vitest + Testing Library):**
  - `frontend/src/services/api.capture.test.ts` — `fetchCaptureStats`, `postAlertLabels`, `downloadTrainingCsv` (blob/anchor invocation, 409/422/503 error extraction)
  - `frontend/src/components/AlertTriagePanel.test.tsx` — 8-category submission with all contributing `flow_ids`, binary mapping (`Benign -> 0`, attack -> `1`), labeled state & error state, demo/replay exclusion badge
  - `frontend/src/screens/screens.capture.test.tsx` — Connect screen capture counts + disabled/enabled export button & reason; Alerts & AlertDetail triage integration; v1.3 simulated-never-safe invariant
- **Static & Build Gates:**
  - `npm --prefix frontend run typecheck`
  - `npm --prefix frontend run check:classes`
  - `npm --prefix frontend test`
  - `npm --prefix frontend run build`
