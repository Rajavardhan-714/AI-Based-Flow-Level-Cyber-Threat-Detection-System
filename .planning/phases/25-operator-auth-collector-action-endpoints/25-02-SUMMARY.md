---
phase: 25
plan: 02
subsystem: frontend-actions
tags: [auth, frontend, collector, containment, vitest]
requires:
  - src/service/auth.py
  - src/service/action_routes.py
provides:
  - Operator token header management (setOperatorToken, getOperatorToken, getOperatorHeaders) in frontend/src/services/api.ts
  - Live collector & containment API clients (configureCollector, testCollectorConnection, rotateCollectorSecret, blockSourceIp)
  - Live action wiring on Connect.tsx and AlertDetail.tsx when connected
affects:
  - frontend/src/services/api.ts
  - frontend/src/screens/Connect.tsx
  - frontend/src/screens/AlertDetail.tsx
  - frontend/src/screens/screens.test.tsx
  - frontend/src/screens/screens.actions.test.tsx
tech-stack:
  added: []
  patterns: [sessionStorage operator token header injection, live-vs-demo-vs-disconnected action gating]
key-files:
  created:
    - frontend/src/screens/screens.actions.test.tsx
  modified:
    - frontend/src/services/api.ts
    - frontend/src/screens/Connect.tsx
    - frontend/src/screens/AlertDetail.tsx
    - frontend/src/screens/screens.test.tsx
key-decisions:
  - "Actions are enabled in Demo Mode (local sample feedback) and when state.connection === 'connected' && !state.isDemoMode (live backend endpoints), while remaining gated with 'Not connected to your network yet' when disconnected."
  - "Used only compiled Tailwind tokens (bg-surface, bg-surface-sunken, border-hairline, text-ink) verified by scripts/check_classes.mjs."
metrics:
  duration: "~15 min"
  completed: "2026-12-08"
---

# Phase 25 Plan 02: Frontend Operator Auth & Live Action Wiring Summary

Wired the React dashboard (`Connect` and `AlertDetail`) to authenticated backend collector and containment endpoints while preserving Demo Mode and disconnected gating (`AUTH-01`, `ACT-01`).

## Accomplishments
- Added `setOperatorToken`, `getOperatorToken`, `getOperatorHeaders`, `configureCollector`, `testCollectorConnection`, `rotateCollectorSecret`, and `blockSourceIp` to `frontend/src/services/api.ts`, forwarding `X-Operator-Token` on capture and action requests when configured.
- Wired `Connect.tsx` "Destination webhook or SIEM collector", "Test connection", and "Reset API secret" actions to live `/actions/collector*` endpoints when connected (including an inline collector configuration form with optional operator token input) while keeping Demo Mode sample notices and disconnected gating intact.
- Wired `AlertDetail.tsx` "Block source" button to `POST /actions/block-source` when connected.
- Added `frontend/src/screens/screens.actions.test.tsx` (3 tests) and updated the disconnected gating assertion in `frontend/src/screens/screens.test.tsx` (`connection: 'loading'`).

## Verification
- `npm --prefix frontend run typecheck` -> passed (0 errors).
- `npm --prefix frontend run check:classes` -> passed (168 token classes, 0 missing).
- `npm --prefix frontend test` -> `32 test files passed (32)`, `220 tests passed (220)`.
- `npm --prefix frontend run build` -> passed (`dist/` built cleanly in 5.67s).
