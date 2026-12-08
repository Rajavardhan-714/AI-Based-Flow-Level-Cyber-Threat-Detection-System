---
phase: 14-scored-flow-capture-foundation
plan: "02"
subsystem: api
tags: [fastapi, sqlite, capture, provenance, health, pytest]

requires:
  - phase: 14-scored-flow-capture-foundation
    plan: "01"
    provides: CaptureStore, build_capture_records, and process_batch(with_features=True)
  - phase: 12-service
    provides: /predict, /health, PredictionResponse, and HealthResponse contracts

provides:
  - Byte-derived compute_model_id provenance identifier
  - app.state.capture_store attach/close in the app lifespan
  - /predict best-effort capture with an optional downgrade-only ?source
  - Additive non-null capture block on /health for 200 and 503
  - tests/test_capture_api.py with 17 endpoint/source/fault-isolation tests

affects: [14-03, 14-04, phase-15-labeling, phase-16-export, phase-18-training-gates]

actuals:
  tokens: 6400
  tasks: 3
  commits: 3
  plan_head_before: ba7be54c3a7cf53b910bc3ec1ec1828b3e047b6f
  plan_head_after: 813d0a0c009097a8a1101fc38a7135c5f849d27c

tech-stack:
  added: []
  patterns:
    - "Byte-derived model identity computed once at startup, never per row"
    - "Capture writes offloaded through anyio.to_thread.run_sync outside the response success path"
    - "Additive health sub-model with a synthesized disabled block when the store is absent"

key-files:
  created:
    - src/service/capture/model_id.py
    - tests/test_capture_api.py
  modified:
    - src/service/capture/__init__.py
    - src/streaming/pipeline.py
    - src/service/app.py
    - src/service/routes.py
    - src/service/schemas.py

key-decisions:
  - "compute_model_id hashes sorted artifact names, basenames, and byte digests; CAPTURE_MODEL_ID overrides it (D-04)."
  - "The disabled capture block is synthesized in /health, so CAPTURE_ENABLED=0 never creates a DB directory."
  - "Capture runs after prediction_responses and before the format branches, so CEF/JSON requests are captured too."
  - "health row_count remains the store's cached startup/prune value; tests assert shape and use store.count() for exact counts."

requirements-completed: [CAP-01, CAP-02, CAP-03]

coverage:
  - id: D1
    description: "Every captured row carries an m1- model identifier derived from the artifact bytes actually loaded, and the identifier changes on a byte, method, or threshold change."
    requirement: CAP-01
    verification:
      - kind: other
        ref: "14-02-PLAN.md Task 1 automated command (printed 'provenance True True')"
        status: pass
      - kind: integration
        ref: "tests/test_capture_api.py#test_predict_single_flow_is_captured"
        status: pass
    human_judgment: false
  - id: D2
    description: "/predict persists single, batch, and every format branch with 77 canonical features, and request/record source declarations can only downgrade."
    requirement: CAP-02
    verification:
      - kind: other
        ref: "14-02-PLAN.md Task 2 automated command (printed 'predict 200 200 live demo 77 2 True')"
        status: pass
      - kind: integration
        ref: "tests/test_capture_api.py#test_query_param_source_downgrades_predict"
        status: pass
      - kind: integration
        ref: "tests/test_capture_api.py#test_baseline_demo_cannot_be_promoted"
        status: pass
      - kind: integration
        ref: "tests/test_capture_api.py#test_live_declaration_with_testnet_ips_is_stored_demo"
        status: pass
    human_judgment: false
  - id: D3
    description: "A failing or unopenable capture store never changes /predict success or /health status semantics; failures only increment failure_count."
    requirement: CAP-03
    verification:
      - kind: integration
        ref: "tests/test_capture_api.py#test_predict_survives_store_write_failure"
        status: pass
      - kind: integration
        ref: "tests/test_capture_api.py#test_unopenable_store_disables_capture_not_service"
        status: pass
      - kind: integration
        ref: "tests/test_capture_api.py#test_health_capture_failure_does_not_change_status"
        status: pass
      - kind: integration
        ref: "tests/test_capture_api.py#test_health_503_preserves_capture_detail"
        status: pass
    human_judgment: false

duration: "~15 min"
completed: 2026-12-07
status: complete
---

# Phase 14 Plan 02: Scored-Flow Capture API Summary

**`/predict` now persists every scored flow with byte-derived model provenance, downgrade-only source authority, and a non-null capture block on `/health` that never changes its 200/503 semantics.**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-12-07T18:21:00+05:30
- **Completed:** 2026-12-07T18:35:00+05:30
- **Tasks:** 3
- **Files modified:** 7 (2 created, 5 modified)
- **Actuals:** ~6,400 tokens (chars/4 over the realized diff) vs 96,000 estimated

## Accomplishments

- `compute_model_id` hashes the sorted artifact names, basenames, and SHA-256 byte digests plus fusion method and threshold, returning an `m1-` identifier once at startup; `CAPTURE_MODEL_ID` overrides it.
- The app lifespan attaches `app.state.capture_store` from `CaptureConfig.from_env()` and closes it on shutdown. A construction failure logs a WARNING and leaves the store `None` without touching `app.state.ready`; `CAPTURE_ENABLED=0` skips construction and creates no DB directory.
- `POST /predict` writes every single, batch, CEF, and JSON/SIEM request through `build_capture_records` with the exact `(N, 77)` matrix from `process_batch(with_features=True)`.
- `?source=` is accepted without a `pattern`, so an unknown value degrades to demo instead of returning 422; per-record `source` downgrades only its row.
- `GET /health` always returns a non-null `capture` object. When the store is absent or disabled the block is exactly `{enabled: false, last_write_at: null, failure_count: 0, row_count: 0}` on both 200 and 503.
- A store write failure leaves the `/predict` body byte-identical and increments `capture.failure_count`; `/health` stays healthy.

## Task Commits

Each task was committed atomically:

1. **Task 1: Model provenance and lifespan store attachment** – `1322179` (feat)
2. **Task 2: /predict capture hook, source inputs, and the additive /health capture block** – `6faa2d1` (feat)
3. **Task 3: Fast-client integration suite for /predict capture, source authority, health, and fault isolation** – `813d0a0` (test)

**Plan metadata:** not committed (`commit_docs: false`).

## Files Created/Modified

- `src/service/capture/model_id.py` – `compute_model_id` over artifact bytes, fusion method, threshold, and override.
- `src/service/capture/__init__.py` – re-exports `compute_model_id`.
- `src/streaming/pipeline.py` – records `artifact_paths` once inside `_load_models`.
- `src/service/app.py` – attaches and closes `app.state.capture_store` with isolated failure handling.
- `src/service/routes.py` – imports `env_positive_int`, adds `?source`, the `/predict` capture hook, and the `/health` capture block.
- `src/service/schemas.py` – adds `CaptureHealth` and the defaulted `HealthResponse.capture`.
- `tests/test_capture_api.py` – session pipeline, client factory, and the 17 named tests.

## Decisions Made

- Capture runs after `prediction_responses` is built and before the format branches, so early CEF/JSON returns are captured (Pitfall 14).
- `health_snapshot()` remains the cached-counter source; `/health` does not run `COUNT(*)` on the request path, and tests use `store.count()` for exact row assertions.
- A defensive `try/except` around the health snapshot reports the enabled block with zero counters instead of failing `/health`.
- The route-local `_env_positive_int` was replaced by the imported `env_positive_int`; `MAX_WS_FRAME_BYTES` and `MAX_STREAM_BATCH` stay module attributes for test monkeypatching.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `hashlib` update calls required bytes, not strings**
- **Found during:** Task 1 (model provenance automated command)
- **Issue:** The research snippet fed f-strings to `hashlib.update`, which raises `TypeError: Strings must be encoded before hashing`.
- **Fix:** Encoded every digest component as UTF-8 before updating the hasher; the identifier format is unchanged.
- **Files modified:** `src/service/capture/model_id.py`
- **Verification:** Task 1 command printed `provenance True True`; byte, method, threshold, and override changes all alter the id.
- **Committed in:** `1322179` (Task 1 commit)

**2. [Rule 3 - Blocking] String monkeypatch target resolved to the FastAPI instance**
- **Found during:** Task 3 (first test run)
- **Issue:** `src/service/__init__.py` re-exports the FastAPI object as `app`, so `monkeypatch.setattr("src.service.app.StreamingInferencePipeline", ...)` resolved to the FastAPI instance and failed with `AttributeError`.
- **Fix:** Hold the real module via `import_module("src.service.app")` and patch `StreamingInferencePipeline` on that module object.
- **Files modified:** `tests/test_capture_api.py`
- **Verification:** `17 passed in 3.69s`.
- **Committed in:** `813d0a0` (Task 3 commit)

---

**Total deviations:** 2 auto-fixed (1 bug, 1 blocking)
**Impact on plan:** Both are mechanical and keep the plan's intent intact. No scope creep; no protected file was edited.

## Issues Encountered

- `health_snapshot().row_count` is the store's startup/prune-cached value, so the health test asserts the block shape and live `last_write_at`/`failure_count` rather than an exact row count; exact counts use `store.count()`.
- The session pipeline fixture and `create_app()` factory keep the whole 17-test matrix at ~3.7 s, well inside the 30 s quick-run budget.

## Known Stubs

None. The `labels` table remains intentionally unused until Phase 15, and `/stream` capture is intentionally deferred to Plan 14-03.

## Threat Flags

None beyond the plan's threat register. No new endpoints, auth paths, or request-driven filesystem access were added; the capture block exposes counters only.

## User Setup Required

None – no external service configuration required (stdlib-only, no new dependencies).

## Next Phase Readiness

- Plan 14-03 can reuse `build_capture_records`, the store accessor, and the `anyio.to_thread.run_sync` pattern for the `/stream` hook.
- Plan 14-04 owns retention/pruning; until then `health_snapshot().row_count` stays at its startup value and `/health` reports cached counters.
- `tests/test_service_api.py` and `tests/test_streaming_pipeline.py` remain unmodified and green.

## Self-Check: PASSED

- Files exist: `src/service/capture/model_id.py`, `tests/test_capture_api.py`, and all five modified paths.
- Commits exist and are ancestors of HEAD: `1322179`, `6faa2d1`, `813d0a0`.
- Task verifications: `provenance True True`; `predict 200 200 live demo 77 2 True`; `17 passed in 3.69s`.
- Regression: `68 passed in 8.73s` (capture store, capture API, service API, streaming pipeline).
- Protected files unchanged: `tests/test_service_api.py`, `tests/test_streaming_pipeline.py`, `tests/test_container_integration.py`.
