# Phase 25 Research: Operator Auth & Collector Action Endpoints

**Phase:** 25 — Operator Auth & Collector Action Endpoints (milestone v1.6)
**Requirements:** AUTH-01, ACT-01
**Researched:** 2026-12-08

---

## Findings

1. **Operator Auth (`src/service/auth.py`):**
   - Configurable via `OPERATOR_API_TOKENS` (`token:operator_id,...` or JSON dict) or `OPERATOR_API_TOKEN`.
   - When unset/empty (local dev/test default), `require_operator` resolves `"operator"` so existing Phase 14–24 tests remain green.
   - When configured, validates `Authorization: Bearer <token>` or `X-Operator-Token: <token>` via `hmac.compare_digest` and returns HTTP 401 on missing/invalid tokens.
   - `labels` table records `operator_id TEXT NOT NULL DEFAULT 'operator'` (migrated idempotently via `PRAGMA table_info(labels)`).
2. **Collector & Containment Endpoints (`src/service/action_routes.py`):**
   - `GET/POST /actions/collector`, `POST /actions/collector/test`, `POST /actions/collector/rotate-secret`, `POST /actions/block-source` (IPv4/IPv6 validated via `ipaddress.ip_address`), all protected by `require_operator`.
3. **Frontend Wiring (`screens.test.tsx:187-234`):**
   - Existing v1.3 tests assert `'Not connected to your network yet'` when `state.connection !== 'connected'` and `!state.isDemoMode`.
   - Enabling live collector/block actions when `state.connection === 'connected'` (and keeping Demo Mode sample behavior when `state.isDemoMode`) preserves 100% of existing tests while making live actions functional.
