---
phase: 14-scored-flow-capture-foundation
plan: "01"
subsystem: database
tags: [sqlite, wals, capture, provenance, source-classification, pytest]

# Dependency graph
requires:
  - phase: 11-streaming
    provides: StreamingInferencePipeline.process_batch and the canonical 77-feature normalizer
  - phase: 12-service
    provides: PredictionResponse field contract and FlowDict request shape
provides:
  - CaptureConfig/CaptureConfig.from_env plus env_positive_int
  - Fail-closed, downgrade-only classify_source with RFC 5737 and fixture-prefix markers
  - CaptureRecord and build_capture_records from the model-input matrix
  - CaptureStore with WAL schema, idempotent upsert, read surface, and health snapshot
  - process_batch(..., with_features=True) returning the exact (N, 77) matrix
  - Repo-wide pytest capture-DB isolation
affects: [14-02, 14-03, 14-04, phase-15-labeling, phase-16-export, phase-18-training-gates]

actuals:
  tokens: 14000
  tasks: 2
  commits: 2
  plan_head_before: bec35099ed4d36d310a657c6552890db08969c95
  plan_head_after: ba7be54c3a7cf53b910bc3ec1ec1828b3e047b6f

tech-stack:
  added: []
  patterns:
    - "One writer connection behind threading.Lock plus a lazily opened read-only WAL reader"
    - "INSERT ... ON CONFLICT(flow_id) DO UPDATE with first_captured_at absent from the update list"
    - "Database-enforced invariants: eligible flag/source CHECK and rank/source CHECK"
    - "Rank-max fail-closed source classifier; no branch can lower the rank"

key-files:
  created:
    - src/service/capture/__init__.py
    - src/service/capture/config.py
    - src/service/capture/source.py
    - src/service/capture/records.py
    - src/service/capture/store.py
    - tests/conftest.py
    - tests/test_capture_store.py
  modified:
    - src/streaming/pipeline.py

key-decisions:
  - "Captured scores are the raw StreamPrediction floats, not the rounded API response values (D-12 provenance)."
  - "Re-score merges source with MAX(rank) and re-derives is_training_eligible inside one SQL statement; labels are never named."
  - "process_batch now reads mapping-based records so a plain dict flow keeps its flow_id, endpoints, ports, protocol, and timing."
  - "env_positive_int lives in `src/service/capture/config.py`; routes.py was left untouched to respect this plan's files_modified (Plan 14-02 can switch the import)."

patterns-established:
  - "Best-effort write wrapper: record_batch raises for tests, record_batch_best_effort logs and counts only."
  - "Feature order and schema hash derive from CIC_IDS2017_ORDERED_FEATURES; no local copy."
  - "Tests never open the DB for flow reads; only the Phase 15 label seed uses direct SQL as a documented seam."

requirements-completed: [CAP-01, CAP-02]

coverage:
  - id: D1
    description: "A flow scored through process_batch(with_features=True) is persisted and readable by flow_id with 77 canonical features in CIC_IDS2017_ORDERED_FEATURES order."
    requirement: CAP-01
    verification:
      - kind: unit
        ref: "tests/test_capture_store.py#test_capture_exposes_77_canonical_features_in_order"
        status: pass
      - kind: other
        ref: "python -c tracer command from 14-01-PLAN.md Task 1 (printed 'captured tracer-001 77 live 1')"
        status: pass
    human_judgment: false
  - id: D2
    description: "Source classification is fail-closed and downgrade-only with deterministic reasons; demo/replay rows are stored but excluded from training-eligible reads."
    requirement: CAP-02
    verification:
      - kind: unit
        ref: "tests/test_capture_store.py#test_fixture_flow_id_auto_downgraded"
        status: pass
      - kind: unit
        ref: "tests/test_capture_store.py#test_testnet_ips_auto_downgraded[192.0.2.0/24-src] (6 parametrizations)"
        status: pass
      - kind: unit
        ref: "tests/test_capture_store.py#test_unknown_source_value_fails_closed"
        status: pass
      - kind: unit
        ref: "tests/test_capture_store.py#test_declared_live_cannot_beat_demo_baseline"
        status: pass
      - kind: unit
        ref: "tests/test_capture_store.py#test_default_eligible_query_excludes_demo_and_replay"
        status: pass
    human_judgment: false
  - id: D3
    description: "A re-score is a single-row last-write upsert that preserves first_captured_at and any existing label."
    requirement: CAP-01
    verification:
      - kind: unit
        ref: "tests/test_capture_store.py#test_rescore_upserts_without_duplicate_row"
        status: pass
      - kind: unit
        ref: "tests/test_capture_store.py#test_label_survives_rescore"
        status: pass
      - kind: unit
        ref: "tests/test_capture_store.py#test_concurrent_record_batch_keeps_single_row"
        status: pass
    human_judgment: false
  - id: D4
    description: "Every test module is isolated from data/capture and runs against a tmp_path database."
    verification:
      - kind: unit
        ref: "tests/conftest.py#_isolate_capture_env"
        status: pass
      - kind: other
        ref: "pytest tests/test_capture_store.py plus 'data/capture' existence guard"
        status: pass
    human_judgment: false

duration: "~40 min"
completed: 2026-12-07
status: complete
---

# Phase 14 Plan 01: Scored-Flow Capture Foundation Summary

**SQLite capture store, fail-closed source classifier, 77-feature record builder, and `process_batch(with_features=True)` write a real scored flow and read it back by `flow_id`.**

## Performance

- **Duration:** ~40 min (session start not instrumented)
- **Started:** 2026-12-07
- **Completed:** 2026-12-07
- **Tasks:** 2
- **Files modified:** 8 (7 created, 1 modified)
- **Scores:** ~14,000 actual tokens vs 72,000 estimated (low-confidence estimate)

## Accomplishments

- A flow scored by the real `StreamingInferencePipeline` is persisted and returned by `CaptureStore.get_flow` with exactly 77 features in canonical order (`captured tracer-001 77 live 1`).
- Re-scoring the same `flow_id` collapses to one row: new scores/model/timestamp, unchanged `first_captured_at`, and an intact operator label.
- Source classification is rank-max fail-closed: demo baseline cannot be promoted, RFC 5737 endpoints and fixture flow-id prefixes downgrade automatically, and unknown values fail closed to demo.
- Demo/replay rows remain readable and auditable but are excluded from `query_training_eligible`; per-source counts are exact.
- Repo-wide autouse isolation redirects every test’s capture database into `tmp_path`, so no suite writes `data/capture/`.

## Task Commits

Each task was committed atomically:

1. **Task 1: End-to-end capture of one scored flow — score, classify, persist, read back** – `964ae30` (feat)
2. **Task 2: Wave 0 test isolation and capture-store unit suite** – `ba7be54` (test)

**Plan metadata:** not committed (`commit_docs: false`).

## Files Created/Modified

- `src/service/capture/config.py` – `CaptureConfig`, `CaptureConfig.from_env`, `env_positive_int`, safe env fallbacks.
- `src/service/capture/source.py` – `SOURCE_RANK`, `RANK_SOURCE`, RFC 5737 networks, `DEFAULT_DEMO_PREFIXES`, `classify_source`.
- `src/service/capture/records.py` – canonical `FEATURE_NAMES`, `feature_schema_hash`, `CaptureRecord`, `build_capture_records` with truncation and wrong-length drops.
- `src/service/capture/store.py` – exact schema DDL, WAL pragmas, one-transaction upsert with rollback, read surface, counts, health snapshot, close.
- `src/service/capture/__init__.py` – package re-exports for Phases 15–18.
- `src/streaming/pipeline.py` – keyword-only `with_features` return and mapping-based record metadata.
- `tests/conftest.py` – autouse capture env isolation plus `capture_store` fixture.
- `tests/test_capture_store.py` – 14 test functions (19 cases with RFC 5737 parametrization).

## Decisions Made

- Kept `env_positive_int` in `src/service/capture/config.py` without editing `routes.py`: the plan's writable-file set excludes `routes.py`, and the acceptance criteria only require the exported helper. Plan 14-02 can switch `routes.py` to import it.
- The flows upsert never names `labels`; `first_captured_at` is absent from the `DO UPDATE` list by design, not omission.
- `busy_timeout` is applied with an integer literal in the PRAGMA (SQLite rejects a bound parameter there); the value comes from validated configuration, never request input.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `process_batch` discarded metadata for plain dict records**
- **Found during:** Task 1 (tracer verification command)
- **Issue:** The plan's tracer command passes a plain `dict` record. `StreamingInferencePipeline.process_batch` only handled `FlowRecord`/`RawFlowEvent` explicitly and fell through to `getattr(...)` defaults, producing `flow_id="unknown-0"`, `0.0.0.0` endpoints, and zero ports. The command could not read `tracer-001` back.
- **Fix:** Added a mapping branch in the prediction-construction loop that reads `flow_id`, `src_ip`, `dst_ip`, ports, protocol, timestamp, and duration via `.get(...)`, mirroring the existing attribute fallback. `FlowDict` (a dict subclass) continues to work through the same branch; non-mapping objects still use the fallback.
- **Files modified:** `src/streaming/pipeline.py`
- **Verification:** Tracer command printed `captured tracer-001 77 live 1`; `tests/test_streaming_pipeline.py` 7 passed; six `/predict` and `/stream` service tests passed.
- **Committed in:** `964ae30` (Task 1 commit)

**2. [Scope boundary] `env_positive_int` duplicated into `config.py` instead of moved out of `routes.py`**
- **Found during:** Task 1 (config module)
- **Issue:** The plan action says the helper is “moved from `routes.py`”, but `src/service/routes.py` is not in this plan's `files_modified` and the plan forbids touching the protected test files.
- **Fix:** Re-implemented the identical rejection-logging behaviour in `src/service/capture/config.py` and exported it; `routes.py` is unchanged.
- **Files modified:** `src/service/capture/config.py`
- **Verification:** `env_positive_int("CAPTURE_MAX_ROWS", 100000)` returns 100000 for the unset case; imports succeed.
- **Committed in:** `964ae30` (Task 1 commit)

---

**Total deviations:** 2 (1 Rule 1 bug fix, 1 scope-boundary adjustment)
**Impact on plan:** Both keep the plan’s intent intact. The dict fix was required for the plan’s own tracer command and also makes the pipeline correct for its documented `dict` input. The helper duplication is behavior-identical and leaves the route import migration to Plan 14-02.

## Issues Encountered

- Two initially written tests used flow ids that themselves matched demo markers (`demo-baseline`, `replay-flow`), so the classifier correctly returned `auto:fixture_flow_id`. Test data was corrected (`baseline-demo-flow`, `declared-replay`, `declared-demo`); production code was not weakened.
- `PRAGMA busy_timeout = ?` is rejected by SQLite; the pragma uses a validated integer literal while every value-bearing statement remains parameterized.

## Known Stubs

None. The `labels` table is created but intentionally unused until Phase 15; the only direct SQLite access in tests is the documented label seed seam.

## Threat Flags

None beyond the plan's threat register. No new endpoints, auth paths, or request-driven filesystem access were added.

## User Setup Required

None – no external service configuration required (phase is stdlib-only).

## Next Phase Readiness

- `CaptureStore` and `build_capture_records` are ready for the Plan 14-02 hook integration and `compute_model_id`.
- The record builder already accepts per-row and batch-level declarations, so `/predict` and `/stream` source plumbing can reuse it unchanged.
- Retention (`prune_now`, row/age bounds) is intentionally deferred to Plan 14-04; `health_snapshot` currently exposes the startup-seeded row count.

## Self-Check: PASSED

- Files exist: all 8 created/modified paths present.
- Commits exist: `964ae30` and `ba7be54` are ancestors of `HEAD`.
- Task 1 tracer command printed `captured tracer-001 77 live 1`.
- Task 2 command: `19 passed in 3.39s`; no `data/capture` directory exists.
- Regression: `tests/test_streaming_pipeline.py` 7 passed; six `/predict`/`/stream`/health service tests passed.
- Protected files unchanged: `tests/test_service_api.py`, `tests/test_container_integration.py`, `tests/test_streaming_pipeline.py`.
