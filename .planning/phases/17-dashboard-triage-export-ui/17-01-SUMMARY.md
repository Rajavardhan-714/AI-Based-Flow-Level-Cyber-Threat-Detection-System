---
phase: 17-dashboard-triage-export-ui
plan: 01
subsystem: frontend-capture-export
tags: [react, typescript, tailwind, blob-download, capture-status]
requires:
  - 16-canonical-csv-export-api
provides:
  - Capture/label types (`CANONICAL_LABEL_CATEGORIES`, `CaptureStatus`, `LabelVerdict`, `LabelApplyResult`)
  - `fetchCaptureStats`, `postAlertLabels`, `downloadTrainingCsv`
  - Connect screen "Training capture & export" card
requirements:
  - UI-01
  - UI-03
status: complete
completed: "2026-12-08"
---

# Phase 17 Plan 01: Capture Status & Gated CSV Export Summary

Implemented capture/label API client helpers, `TelemetryContext` verdict/status state, and the Connect screen "Training capture & export" card with native `Blob` + `<a download>` CSV export and demo/replay gating (`UI-01`, `UI-03`).

## Verification
- `npm --prefix frontend test -- src/services/api.capture.test.ts`: **3 passed**
- `npm --prefix frontend test -- src/screens/screens.capture.test.tsx`: **5 passed**
