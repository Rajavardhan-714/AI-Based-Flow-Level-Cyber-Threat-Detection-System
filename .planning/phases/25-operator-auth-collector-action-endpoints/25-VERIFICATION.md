---
phase: 25
verified: 2026-12-08
status: passed
requirements:
  - AUTH-01
  - ACT-01
---

# Phase 25 Verification: Operator Auth & Collector Action Endpoints

**Status:** PASSED

## Requirements Coverage
| Requirement | Description | Status | Evidence |
| --- | --- | --- | --- |
| `AUTH-01` | Operator authentication/authorization protects triage, export, and collector-action endpoints with auditable operator identity in `labels`. | Verified | `src/service/auth.py` (`require_operator`), `operator_id` column + migration in `src/service/capture/store.py`, `Depends(require_operator)` on `/capture/*` & `/actions/*`, `X-Operator-Token` support in `frontend/src/services/api.ts`, `tests/test_operator_auth_actions.py`. |
| `ACT-01` | Backend collector-configuration/test/block endpoints replace the currently gated placeholder actions on Connect and AlertDetail. | Verified | `src/service/action_routes.py` (`GET/POST /actions/collector`, `POST /actions/collector/test`, `POST /actions/collector/rotate-secret`, `POST /actions/block-source`), `Connect.tsx` & `AlertDetail.tsx` live wiring, `frontend/src/screens/screens.actions.test.tsx`. |

## Automated Checks
1. **Backend pytest suite (`.\.venv\Scripts\python.exe -m pytest tests/ -q -p no:cov`):** `329 passed, 2 skipped`.
2. **Frontend TypeScript (`npm --prefix frontend run typecheck`):** passed (0 errors).
3. **Frontend Tailwind class gate (`npm --prefix frontend run check:classes`):** passed (168 token classes evaluated, 0 missing).
4. **Frontend Vitest suite (`npm --prefix frontend test`):** `32 passed (32)` files, `220 passed (220)` tests.
5. **Frontend production build (`npm --prefix frontend run build`):** passed (`dist/index.html`, `dist/assets/index-BwJnjQDe.css`, `dist/assets/index-3PlPj3Un.js`).
