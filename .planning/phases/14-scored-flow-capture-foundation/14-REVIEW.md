---
phase: 14-scored-flow-capture-foundation
reviewed: 2026-12-08T08:30:00Z
depth: standard
files_reviewed: 10
files_reviewed_list:
  - src/service/capture/__init__.py
  - src/service/capture/config.py
  - src/service/capture/model_id.py
  - src/service/capture/records.py
  - src/service/capture/source.py
  - src/service/capture/store.py
  - src/service/app.py
  - src/service/routes.py
  - src/service/schemas.py
  - src/streaming/pipeline.py
findings:
  critical: 0
  warning: 1
  info: 2
  total: 3
status: issues_found
---

# Phase 14: Code Review Report

**Reviewed:** 2026-12-08T08:30:00Z
**Depth:** standard
**Files Reviewed:** 10
**Status:** issues_found

## Summary

Reviewed the Phase 14 capture foundation (store, records, source classifier, provenance, config, app lifespan wiring, endpoint hooks, health schema, and the `with_features` pipeline change). The SQL is fully parameterized, the fail-closed source ladder and DB CHECK constraints agree, retention runs after the insert commit in its own transaction with rollback, and both endpoint hooks isolate capture failures from inference. One functional configuration gap and two minor maintainability items were found; no security or data-loss defects.

## Critical Issues

None.

## Warnings

### WR-01: `CAPTURE_DEMO_FLOW_PREFIXES` is parsed but never applied

**File:** `src/service/routes.py:216`, `src/service/routes.py:411`
**Issue:** `CaptureConfig.from_env()` reads `CAPTURE_DEMO_FLOW_PREFIXES` into `config.demo_prefixes`, but both `build_capture_records(...)` call sites omit `prefixes=`, so the builder always uses `DEFAULT_DEMO_PREFIXES`. An operator who tightens or extends the fixture-prefix list sees no effect: the configured downgrade prefix set is silently ignored. This weakens T-14-01's configurable fail-closed marker surface and makes a documented env var a no-op.
**Fix:**
```python
rows = build_capture_records(
    records=records,
    predictions=predictions,
    features=feat_matrix,
    baseline=connection_source,
    model_id=store.model_id,
    captured_at=captured_at,
    declared_sources=[frame_source] * len(records),
    prefixes=store.config.demo_prefixes,
)
```
Apply the same `prefixes=store.config.demo_prefixes` argument to the `/predict` call, and add a test that sets `CAPTURE_DEMO_FLOW_PREFIXES` and asserts the custom prefix downgrades to `demo`.

## Info

### IN-01: `_last_prune_at` is write-only dead state

**File:** `src/service/capture/store.py:186`, `src/service/capture/store.py:369`
**Issue:** `self._last_prune_at` is initialized and assigned after a successful prune but never read by `health_snapshot()`, `prune_now()`, or any caller. It is unused state that suggests a health surface that does not exist (contrast `_last_write_at`, which `/health` exposes).
**Fix:** Either remove the attribute, or expose it as a `last_prune_at` field in `health_snapshot()`/`CaptureHealth` if prune observability is intended.

### IN-02: `record_batch` reports input rows, not distinct rows upserted

**File:** `src/service/capture/store.py:249-286`
**Issue:** `record_batch` returns `len(batch)`. When a single batch contains duplicate `flow_id`s, `executemany` upserts them into one row but the method reports N rows written. The docstring promises "the number of rows written". No current caller uses the return value, so impact is latent, but it will mislead the Phase 15 label/export work if it starts counting writes.
**Fix:** Document the value as "rows submitted" or compute the distinct id count:
```python
return len({row.flow_id for row in batch})
```

---

_Reviewed: 2026-12-08T08:30:00Z_
_Reviewer: GSD code reviewer (standard depth, inline fallback)_
_Depth: standard_
