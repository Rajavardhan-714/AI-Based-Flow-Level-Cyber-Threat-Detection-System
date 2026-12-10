---
phase: 23-bidirectional-alert-correlation
plan: 01
subsystem: frontend-alert-correlation
tags: [alert-correlation, bidirectional, responder-flows]
requires:
  - 22-safe-artifact-promotion-rollback
provides:
  - `findMatchingOngoingIndex` bidirectional responder-flow correlation
requirements:
  - CORR-01
status: complete
completed: "2026-12-08"
---

# Phase 23 Plan 01: Bidirectional Alert Correlation Summary

Implemented bidirectional responder-flow fallback matching (`findMatchingOngoingIndex`) in `frontend/src/services/alertCorrelation.ts` so reply flows (`server -> client`) merge into the active `Ongoing` initiator alert within the 60s/900s window (`CORR-01`).

## Verification
- `npm --prefix frontend run typecheck`: **0 errors**
- `npm --prefix frontend test -- src/services/alertCorrelation.test.ts`: **22 passed**
