---
phase: 17-dashboard-triage-export-ui
verified: "2026-12-08T10:12:00Z"
status: passed
score: 3/3 requirements verified
---

# Phase 17 Verification: Dashboard Triage & Export UI

**Status:** `passed`
**Score:** 3/3 requirements verified

| Requirement | Status | Evidence |
|---|---|---|
| UI-01 | SATISFIED | `Connect.tsx` displays `GET /capture/stats` counts and gates `Training export (CSV)` with plain-language reasons; native `Blob` + `<a download>` in `captureExport.ts` with zero new `package.json` deps. |
| UI-02 | SATISFIED | `AlertTriagePanel.tsx` in `Alerts.tsx` and `AlertDetail.tsx` submits all contributing `flow_ids` for any of the 8 canonical categories to `POST /capture/labels`, updating labeled state and surfacing errors truthfully. |
| UI-03 | SATISFIED | Demo/replay items carry visible exclusion badges, cannot enable training export, and `deriveHeroStatus` preserves the v1.3 simulated-never-safe invariant. |

## Gates
- `typecheck`: **0 errors**
- `check:classes`: **168 token classes, 0 missing**
- `vitest run`: **30 files, 213 passed**
- `vite build`: **passed (6.25s)**
