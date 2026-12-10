---
phase: 25
plan: 01
subsystem: service-auth-actions
tags: [auth, audit, operator, collector, containment]
requires:
  - src/service/capture/store.py
  - src/service/capture/labels.py
  - src/service/label_routes.py
  - src/service/app.py
provides:
  - src/service/auth.py
  - src/service/action_routes.py
  - operator_id column in SQLite labels table
  - POST/GET /actions/collector, POST /actions/collector/test, POST /actions/collector/rotate-secret, POST /actions/block-source
affects:
  - src/service/capture/store.py
  - src/service/capture/labels.py
  - src/service/label_routes.py
  - src/service/schemas.py
  - src/service/app.py
tech-stack:
  added: []
  patterns: [constant-time hmac.compare_digest token lookup, idempotent SQLite schema migration, FastAPI Depends(require_operator)]
key-files:
  created:
    - src/service/auth.py
    - src/service/action_routes.py
    - tests/test_operator_auth_actions.py
  modified:
    - src/service/capture/store.py
    - src/service/capture/labels.py
    - src/service/label_routes.py
    - src/service/schemas.py
    - src/service/app.py
key-decisions:
  - "When OPERATOR_API_TOKENS and OPERATOR_API_TOKEN are unset, require_operator returns 'operator' so existing unauthenticated local/test flows remain backwards-compatible."
  - "Token verification uses hmac.compare_digest across configured token:operator_id entries to prevent timing leaks."
metrics:
  duration: "~15 min"
  completed: "2026-12-08"
---

# Phase 25 Plan 01: Operator Auth & Collector Action Endpoints (Backend) Summary

Implemented backend operator token authentication, SQLite `operator_id` label auditing, and live collector/containment action endpoints (`AUTH-01`, `ACT-01`).

## Accomplishments
- Added `src/service/auth.py` with `load_operator_tokens()` (supporting `OPERATOR_API_TOKENS` `token:operator_id` pairs and `OPERATOR_API_TOKEN`) and `require_operator()` using `hmac.compare_digest` over `X-Operator-Token` / `Authorization: Bearer <token>`.
- Added `operator_id TEXT NOT NULL DEFAULT 'operator'` to the SQLite `labels` schema in `src/service/capture/store.py` with an idempotent `PRAGMA table_info(labels)` migration for existing databases.
- Updated `src/service/capture/labels.py`, `src/service/schemas.py`, and `src/service/label_routes.py` so `POST /capture/labels`, `GET /capture/stats`, and `GET /capture/export` enforce `Depends(require_operator)` and persist/return `operator_id`.
- Created `src/service/action_routes.py` (`ActionRegistry`, `GET/POST /actions/collector`, `POST /actions/collector/test`, `POST /actions/collector/rotate-secret`, `POST /actions/block-source`) and mounted it in `src/service/app.py`.
- Added `tests/test_operator_auth_actions.py` verifying token rejection (`401`/`403`), `operator_id` persistence, collector CRUD/test/secret rotation, and source IP block persistence.

## Verification
- `.\.venv\Scripts\python.exe -m pytest tests/test_operator_auth_actions.py tests/test_capture_labels_api.py tests/test_capture_export_api.py -q -p no:cov` -> `19 passed in 3.10s`.
- Full backend suite: `.\.venv\Scripts\python.exe -m pytest tests/ -q -p no:cov` -> `329 passed, 2 skipped`.
