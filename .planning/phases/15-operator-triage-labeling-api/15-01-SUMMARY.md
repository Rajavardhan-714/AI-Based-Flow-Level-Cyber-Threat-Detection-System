---
phase: 15-operator-triage-labeling-api
plan: 01
subsystem: service-capture-labeling
tags: [fastapi, sqlite, pydantic, capture-store, operator-triage]
requires:
  - 14-scored-flow-capture-foundation
provides:
  - LabelStoreMixin (`apply_labels`, `get_label`, `_existing_flow_ids`)
  - `CANONICAL_LABEL_CATEGORIES`
  - `POST /capture/labels` endpoint (`label_router`)
  - `LabelRequest`, `LabelVerdict`, `LabelApplyResponse` schemas
affects:
  - src/service/capture/labels.py
  - src/service/capture/store.py
  - src/service/capture/__init__.py
  - src/service/schemas.py
  - src/service/label_routes.py
  - src/service/app.py
tech-stack:
  added: []
  patterns:
    - Mixin separation (`LabelStoreMixin`) to keep `CaptureStore` modular
    - Atomic `BEGIN IMMEDIATE` SQLite upsert with literal `label_source = 'operator'`
    - AnyIO worker-thread offloading (`anyio.to_thread.run_sync`) for DB writes
key-files:
  created:
    - src/service/capture/labels.py
    - src/service/label_routes.py
    - tests/test_capture_labels_store.py
    - tests/test_capture_labels_api.py
  modified:
    - src/service/capture/store.py
    - src/service/capture/__init__.py
    - src/service/schemas.py
    - src/service/app.py
decisions:
  - Separated operator labeling SQL and mixin methods into `src/service/capture/labels.py` to keep `store.py` near its baseline line count.
  - Enforced `Benign <-> 0` and attack category `<-> 1` cross-field validation plus `extra="forbid"` at the Pydantic boundary before any SQLite transaction begins.
requirements:
  - LBL-01
  - LBL-02
  - LBL-03
status: complete
completed: "2026-12-08"
---

# Phase 15 Plan 01: Operator Triage & Labeling API (Wave 1) Summary

Delivered the end-to-end `POST /capture/labels` operator triage labeling slice and store-level persistence invariants (`LBL-01`, `LBL-02`, `LBL-03`) with zero new dependencies and zero regressions in Phase 14 capture suites.

## What Was Implemented

- **`src/service/capture/labels.py`** (136 lines):
  - Defined `CANONICAL_LABEL_CATEGORIES` matching `STANDARD_META_CATEGORIES` in `src/data/loaders/base.py`, along with request/field bounds (`MAX_FLOW_IDS_PER_REQUEST = 1000`, `MAX_FLOW_ID_LENGTH = 256`, `MAX_LABEL_RAW_LENGTH = 512`, `MAX_OPERATOR_NOTE_LENGTH = 2048`, `_EXISTING_FLOW_ID_CHUNK = 500`).
  - Implemented `LabelStoreMixin` with chunked `_existing_flow_ids`, atomic `BEGIN IMMEDIATE` `apply_labels` (deduplicating `flow_ids` in order, hardcoding `label_source = 'operator'`, using server UTC clock `labeled_at`, replacing in-place on `ON CONFLICT(flow_id)`, and ignoring unknown `flow_ids` without creating phantom rows), and read-only `get_label`.
- **`src/service/capture/store.py` & `src/service/capture/__init__.py`**:
  - Updated `CaptureStore` to inherit `LabelStoreMixin` and re-exported `CANONICAL_LABEL_CATEGORIES`.
- **`src/service/schemas.py`**:
  - Added `LabelCategory`, `LabelRequest` (`ConfigDict(extra="forbid")`, `StrictInt`, `@model_validator` enforcing `Benign` <-> `0` and attack categories <-> `1`), `LabelVerdict` (`label_source: Literal["operator"] = "operator"`), and `LabelApplyResponse`.
- **`src/service/label_routes.py` & `src/service/app.py`** (83 lines):
  - Added `label_router` with `POST /capture/labels`, returning `503` when capture store is disabled/absent, `404` when all `flow_ids` are unknown, `500` with sanitized message on persistence error, and `200` on partial/full apply via `anyio.to_thread.run_sync`.
  - Registered `label_router` in `create_app()`.
- **`tests/test_capture_labels_api.py` & `tests/test_capture_labels_store.py`**:
  - Added tracer integration test `test_lbl01_tracer_post_labels_round_trip` and 6 store-level unit tests covering mixed known/unknown ids, order-preserving dedupe, clock-injected relabeling, empty/disabled no-op, `ON DELETE CASCADE` prune behavior, and `STANDARD_META_CATEGORIES` parity.

## Verification Results

- `.\.venv\Scripts\python.exe -m pytest tests/test_capture_labels_store.py tests/test_capture_labels_api.py -v -p no:cov`: **7 passed in 4.50s**
- `.\.venv\Scripts\python.exe -m pytest tests/test_capture_store.py tests/test_capture_retention.py tests/test_capture_api.py -q -p no:cov`: **54 passed in 12.45s**

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Missing parent directory in `test_apply_labels_empty_or_disabled_is_noop`**
- **Found during:** Task 2
- **Issue:** `CaptureStore` expects its `db_path` parent directory to exist when `enabled=True`; `tmp_path / "enabled"` had not been created before constructing `enabled_store`.
- **Fix:** Added `enabled_dir.mkdir(parents=True, exist_ok=True)` in `test_apply_labels_empty_or_disabled_is_noop`.
- **Files modified:** `tests/test_capture_labels_store.py`

## Self-Check: PASSED

- All 8 created/modified files exist on disk and pass all 7 new tests and 54 Phase 14 capture regression tests.
