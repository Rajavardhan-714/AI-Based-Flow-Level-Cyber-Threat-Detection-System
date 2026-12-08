# Phase 14: Code Review Fixes

Review under fix: `14-REVIEW.md` (`/gsd-code-review 14`).

## Fixed Issues

### WR-01: `CAPTURE_DEMO_FLOW_PREFIXES` is parsed but never applied

**File:** `src/service/routes.py:216`, `src/service/routes.py:411`
**Commit:** `f5a36da`
**Fix:** Both `build_capture_records(...)` call sites in `src/service/routes.py` now pass `prefixes=store.config.demo_prefixes`, so the operator-configured fixture-prefix set actually reaches `classify_source` instead of silently falling back to `DEFAULT_DEMO_PREFIXES`.
**Test:** `tests/test_capture_api.py::test_configured_demo_prefixes_are_applied` sets `CAPTURE_DEMO_FLOW_PREFIXES=custom-prefix-` and asserts the custom prefix is stored as `demo` (`auto:fixture_flow_id`) while a default-prefixed id (`sample-001`) remains `live`, proving both wiring and replace semantics.
**Verification:** `pytest tests/test_capture_store.py tests/test_capture_api.py tests/test_capture_retention.py tests/test_service_api.py -q` → 78 passed.

## Open Issues

The remaining Info findings (IN-01 dead `_last_prune_at`, IN-02 `record_batch` return count) are recorded `open` in `14-REVIEW-DISPOSITION.md`; neither affects behavior and both are candidates for the Phase 15 store touch.
