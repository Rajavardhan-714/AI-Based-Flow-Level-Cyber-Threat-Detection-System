---
phase: 16-canonical-csv-export-api
plan: 01
subsystem: service-capture-export
tags: [fastapi, streaming, csv, sqlite, formula-injection, training-export]
requires:
  - 15-operator-triage-labeling-api
provides:
  - ExportStoreMixin (`count_exportable_flows`, `iter_export_csv_chunks`)
  - `EXPORT_CSV_COLUMNS` (95-column canonical schema), `EXPORT_SOURCE_DATASET`, `sanitize_csv_cell`
  - `GET /capture/export.csv` gated streaming endpoint
affects:
  - src/service/capture/export.py
  - src/service/capture/store.py
  - src/service/capture/__init__.py
  - src/service/label_routes.py
  - tests/test_capture_export_store.py
  - tests/test_capture_export_api.py
tech-stack:
  added: []
  patterns:
    - Dedicated read-only WAL SQLite snapshot (`PRAGMA query_only = ON`, `fetchmany(256)`) for lazy CSV streaming
    - Starlette `iterate_in_threadpool` + `StreamingResponse` for non-blocking chunked downloads
    - String-only CSV formula neutralization preserving negative numeric values
requirements:
  - EXP-01
  - EXP-02
  - EXP-03
  - EXP-04
status: complete
completed: "2026-12-08"
---

# Phase 16 Plan 01: Canonical CSV Export API Summary

Delivered the gated, injection-safe, streaming canonical CSV export endpoint (`GET /capture/export.csv`) and `ExportStoreMixin` (`EXP-01`–`EXP-04`) with zero new third-party dependencies and zero regressions.

## What Was Implemented

- **`src/service/capture/export.py`**:
  - Defined `EXPORT_SOURCE_DATASET = "sentinel_captured_v1"`, `METADATA_COLUMNS` (5 `BaseDatasetLoader` columns), `PROVENANCE_COLUMNS` (13 columns), and `EXPORT_CSV_COLUMNS` (95 columns total ending with all 77 `CIC_IDS2017_ORDERED_FEATURES`).
  - Implemented `map_protocol_standard` (`6->TCP`, `17->UDP`, `1->ICMP`, else `OTHER`) and `sanitize_csv_cell` (neutralizes leading `=`, `+`, `-`, `@`, `\t`, `\r` on string cells without altering numeric columns).
  - Implemented `ExportStoreMixin.count_exportable_flows()` and `iter_export_csv_chunks(batch_size=256)` filtering strictly to `f.is_training_eligible = 1 AND l.label_source = 'operator'`.
- **`src/service/capture/store.py` & `src/service/capture/__init__.py`**:
  - Updated `CaptureStore` to inherit `ExportStoreMixin` and re-exported `EXPORT_CSV_COLUMNS`, `EXPORT_SOURCE_DATASET`, and `sanitize_csv_cell`.
- **`src/service/label_routes.py`**:
  - Added `GET /capture/export.csv` (`export_capture_csv`), returning `503` when capture is disabled, `409` when 0 eligible operator-labeled flows exist, and `200 text/csv` `StreamingResponse` with `Content-Disposition: attachment; filename="sentinel_captured_v1_<utc>.csv"`.
- **`tests/test_capture_export_store.py` & `tests/test_capture_export_api.py`**:
  - Added 5 store unit tests and 6 API integration tests covering `EXP-01`–`EXP-04`, lazy `fetchmany` batching, `409`/`503` gates, non-operator/demo/replay exclusion, formula-injection neutralization, and `pandas.read_csv` numeric dtype round-trip.

## Verification Results

- `.\.venv\Scripts\python.exe -m pytest tests/test_capture_export_store.py tests/test_capture_export_api.py tests/test_capture_labels_store.py tests/test_capture_labels_api.py tests/test_capture_store.py tests/test_capture_api.py tests/test_capture_retention.py tests/test_service_api.py -q -p no:cov`: **110 passed in 14.95s**
- `.\.venv\Scripts\python.exe -m pytest tests/ -q -p no:cov`: **304 passed, 2 skipped, 21 warnings in 80.49s**

## Self-Check: PASSED
