---
phase: 15-operator-triage-labeling-api
plan: 02
subsystem: service-capture-labeling
tags: [fastapi, sqlite, pydantic, capture-store, operator-triage, status-api]
requires:
  - 15-01
provides:
  - LabelStoreMixin.label_status (single-snapshot read query)
  - GET /capture/stats endpoint (`get_capture_stats`)
  - CaptureExcludedCounts, CaptureStatusResponse schemas
  - Full LBL-01..LBL-04 unit and integration test suites
affects:
  - src/service/capture/labels.py
  - src/service/schemas.py
  - src/service/label_routes.py
  - tests/test_capture_labels_store.py
  - tests/test_capture_labels_api.py
tech-stack:
  added: []
  patterns:
    - Single read-only SQLite snapshot (`BEGIN`...`COMMIT` under `_read_lock`) for consistent aggregate counts
    - Server-side `is_training_eligible = 1` filtering for `eligible_labeled` and `per_category`
key-files:
  created: []
  modified:
    - src/service/capture/labels.py
    - src/service/schemas.py
    - src/service/label_routes.py
    - tests/test_capture_labels_store.py
    - tests/test_capture_labels_api.py
decisions:
  - Computed `per_category` over `is_training_eligible = 1` (`live`) labeled flows only, while keeping `labeled` over all joined flows and `excluded` over `demo`/`replay`.
  - Used `NOT EXISTS` for `unlabeled` and `JOIN flows` for `labeled` inside a single read-only `BEGIN`...`COMMIT` transaction to prevent snapshot skew.
requirements:
  - LBL-01
  - LBL-02
  - LBL-03
  - LBL-04
status: complete
completed: "2026-12-08"
---

# Phase 15 Plan 02: Operator Triage & Labeling API (Wave 2) Summary

Delivered the single-snapshot capture/labeling status endpoint (`GET /capture/stats` for `LBL-04`) and the complete automated unit, integration, and security-boundary gate suite covering `LBL-01` through `LBL-04`.

## What Was Implemented

- **`src/service/capture/labels.py`** (219 lines):
  - Added status SQL constants (`_STATUS_CAPTURED_SQL`, `_STATUS_LABELED_SQL`, `_STATUS_UNLABELED_SQL`, `_STATUS_ELIGIBLE_SQL`, `_STATUS_ELIGIBLE_LABELED_SQL`, `_STATUS_PER_CATEGORY_SQL`, `_STATUS_EXCLUDED_SQL`).
  - Implemented `LabelStoreMixin.label_status()` executing all 7 queries inside a single read-only `BEGIN`...`COMMIT` snapshot under `self._read_lock`, zero-initializing all 8 `CANONICAL_LABEL_CATEGORIES` keys and `excluded = {"demo": 0, "replay": 0}`, and filtering `eligible_labeled` and `per_category` to `is_training_eligible = 1`.
- **`src/service/schemas.py`** (223 lines):
  - Added `CaptureExcludedCounts` (`demo`, `replay`) and `CaptureStatusResponse` (`captured`, `labeled`, `unlabeled`, `eligible`, `eligible_labeled`, `per_category`, `excluded`).
- **`src/service/label_routes.py`** (115 lines):
  - Added `GET /capture/stats` (`get_capture_stats`), offloading `store.label_status` via `anyio.to_thread.run_sync`, returning `503` when capture store is disabled/absent, and `500` with a sanitized message on read error.
- **`tests/test_capture_labels_store.py` & `tests/test_capture_labels_api.py`**:
  - Added 3 `label_status()` unit tests (demo/replay exclusion, 8-key `per_category` + relabeling, prune `ON DELETE CASCADE` updates) and 10 API integration tests covering `LBL-01`..`LBL-04`, 422 no-write invariants (unknown category, binary/category mismatch, booleans, empty/oversized/long `flow_ids`, forged `label_source`), Attack→Benign relabeling, 200 mixed known/unknown, 404 all-unknown, `GET /capture/stats` mix & relabeling, and 503 when `CAPTURE_ENABLED=0`.

## Verification Results

- `.\.venv\Scripts\python.exe -m pytest tests/test_capture_labels_store.py tests/test_capture_labels_api.py tests/test_capture_store.py tests/test_capture_api.py tests/test_capture_retention.py tests/test_service_api.py -q -p no:cov`: **99 passed in 10.99s**

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `replay-1` flow_id auto-downgraded to `demo` by `DEFAULT_DEMO_PREFIXES`**
- **Found during:** Task 2 (`test_get_capture_stats_exact_counts_for_seeded_mix_and_relabel`)
- **Issue:** `src/service/capture/source.py` classifies any `flow_id` starting with `"replay-"` as `demo` (`rank = 2`), so `/predict?source=replay` with `flow_id="replay-1"` produced `{"demo": 3, "replay": 0}` instead of `{"demo": 2, "replay": 1}`.
- **Fix:** Changed the test's replay flow ID from `"replay-1"` to `"pcap-1"` so `/predict?source=replay` classifies as `replay`.
- **Files modified:** `tests/test_capture_labels_api.py`

## Self-Check: PASSED

- All 5 modified files exist on disk, stay well under the 500-line target, and all 99 Phase 15 + Phase 14/service regression tests pass.
