---
phase: 14-scored-flow-capture-foundation
plan: "04"
subsystem: capture-store
tags: [sqlite, retention, pruning, pytest, lifespan]

# Dependency graph
requires:
  - phase: 14-scored-flow-capture-foundation
    plan: "01"
    provides: CaptureStore, CaptureConfig, CaptureRecord, feature schema helpers
  - phase: 14-scored-flow-capture-foundation
    plan: "02"
    provides: app.state.capture_store lifespan attach + prune-safe startup

provides:
  - Row-cap retention (CAPTURE_MAX_ROWS, default 100000) with unlabeled-first deletion
  - Age-cap retention (CAPTURE_MAX_AGE_DAYS, default 30) applied to labeled and unlabeled rows
  - Opportunistic prune after the insert commit, in its own BEGIN IMMEDIATE transaction
  - Startup prune bounded at boot without affecting app.state.ready
  - prune_now() public, failure-swallowing entry point for startup and tests
  - Exact cached row-count refresh inside the prune transaction
  - Eight retention tests covering bounds, ordering, age, cascade, failure isolation, idempotency, config sourcing, and concurrency

affects: [phase-15-labeling, phase-16-export, phase-18-training-gates]

actuals:
  tokens: 2800
  tasks: 2
  commits: 2
  plan_head_before: de75ff8d58eb770b444cae6aa907f9317be40bbd
  plan_head_after: b98779d168ee9fed267aa9d025cc8eb90908f4f8

tech-stack:
  added: []
  patterns:
    - "Prune strictly after the insert COMMIT, never sharing a transaction with the write path"
    - "BEGIN IMMEDIATE + ROLLBACK-before-re-raise so a failed prune cannot leave the writer inside an explicit transaction"
    - "Delete batches bounded by PRUNE_DELETE_LIMIT = 5000 with rowcount accounting"
    - "Age cutoff formatted exactly like stored captured_at (UTC ISO-8601 microseconds + Z) for lexicographic ordering"

key-files:
  created:
    - tests/test_capture_retention.py
  modified:
    - src/service/capture/store.py
    - src/service/app.py

key-decisions:
  - "Age expiry runs first and applies to labeled rows; the row cap deletes oldest unlabeled before any labeled row (D-06)."
  - "Prune failures are logged as capture_prune_failed and never increment the write failure counter or propagate to inference (D-08)."
  - "last_write_at is advanced only by record_batch after a successful insert; prune uses a separate internal _last_prune_at (D-11)."
  - "Hard DELETE only: no archive table, file, or soft-delete column (D-07)."

patterns-established:
  - "Retention tests seed label rows through a documented direct sqlite3 helper because the operator label API ships in Phase 15."
  - "App-level retention tests use create_app() with the session pipeline fixture; store-level tests construct CaptureStore directly against tmp_path."

requirements-completed: [CAP-04]

coverage:
  - id: D1
    description: "Writing past CAPTURE_MAX_ROWS converges to the cap, deleting oldest unlabeled rows before any labeled row."
    requirement: CAP-04
    verification:
      - kind: unit
        ref: "tests/test_capture_retention.py#test_row_cap_prunes_unlabeled_before_labeled"
        status: pass
      - kind: other
        ref: "14-04-PLAN.md Task 1 automated command (printed 'retention 10 True True')"
        status: pass
    human_judgment: false
  - id: D2
    description: "Rows older than CAPTURE_MAX_AGE_DAYS are deleted regardless of label state, and the cutoff is derived from config; pruned labels cascade."
    requirement: CAP-04
    verification:
      - kind: unit
        ref: "tests/test_capture_retention.py#test_age_limit_prunes_old_rows"
        status: pass
      - kind: unit
        ref: "tests/test_capture_retention.py#test_age_limit_applies_to_labeled_rows"
        status: pass
      - kind: unit
        ref: "tests/test_capture_retention.py#test_age_cutoff_comes_from_config"
        status: pass
    human_judgment: false
  - id: D3
    description: "Pruning is opportunistic and failure-isolated, idempotent on unchanged data, refreshes the cached count inside the prune transaction, and leaves last_write_at untouched."
    requirement: CAP-04
    verification:
      - kind: unit
        ref: "tests/test_capture_retention.py#test_prune_failure_does_not_raise_or_lose_insert"
        status: pass
      - kind: unit
        ref: "tests/test_capture_retention.py#test_prune_is_idempotent"
        status: pass
      - kind: unit
        ref: "tests/test_capture_retention.py#test_prune_refreshes_cached_row_count"
        status: pass
      - kind: unit
        ref: "tests/test_capture_retention.py#test_prune_concurrent_with_writes"
        status: pass
    human_judgment: false

duration: "~15 min"
completed: 2026-12-07
status: complete
---

# Phase 14 Plan 04: Retention Policy Summary

**The capture store is now bounded by a configurable row cap and age cap, prunes oldest unlabeled rows before any labeled row, runs opportunistically after insert commits, and survives prune failures without ever failing inference or losing a freshly written row.**

## Performance

- **Duration:** ~15 min (executor committed both tasks; session quota ended before the summary)
- **Started/Completed:** 2026-12-07
- **Tasks:** 2
- **Files modified:** 2 source + 1 test (`src/service/capture/store.py`, `src/service/app.py`, `tests/test_capture_retention.py`)
- **Actuals:** ~2,800 tokens (chars/4 over the realized diff) vs 64,000 estimated (low-confidence estimate)

## Accomplishments

- `CaptureStore` gained `PRUNE_DELETE_LIMIT = 5000`, `_writes_since_prune`, `_last_prune_at`, `_now_utc()`, `prune_now()`, and `_prune()`.
- `record_batch` increments the write counter only after the insert COMMIT; when the interval is reached it runs `_prune()` in its own transaction with a local `capture_prune_failed` log and no re-raise.
- `_prune` deletes age-expired rows first (`captured_at < cutoff`, cap-config-derived), then loops oldest-unlabeled before oldest-labeled while `excess > 0`, using `rowcount` and `LIMIT`.
- `_row_count` is refreshed with an exact `COUNT(*)` inside the prune transaction; `_last_write_at` is never touched by prune, preserving D-11 semantics.
- Startup calls `store.prune_now()` inside its own guard, so a boot-time prune cannot change `app.state.ready`.
- `prune_now()` swallows failures and returns 0; `_prune` rolls back before re-raising to internal callers.
- Eight retention tests pin bounds, ordering, age, cascade, failure isolation, idempotency, config sourcing, and concurrent writes.

## Task Commits

Each task was committed atomically:

1. **Task 1: Retention pruning, opportunistic trigger, and startup prune** – `96fd692` (feat)
2. **Task 2: Retention unit suite** – `b98779d` (test)

**Plan metadata:** not committed (`commit_docs: false`; SUMMARY left untracked).

## Files Created/Modified

- `src/service/capture/store.py` (498 lines) — retention SQL constants, `_prune`, `prune_now`, `_now_utc`, interval accounting, exact count refresh, rollback-before-raise.
- `src/service/app.py` (156 lines) — guarded startup `prune_now()` after store attach.
- `tests/test_capture_retention.py` (289 lines) — `_seed_label` Phase 15 seam and the eight retention tests.

## Decisions Made

- Age expiry is unconditional across label state; only the row-cap path is label-ordered (D-06, D-07).
- A prune batch is bounded at 5,000 rows per statement to keep each pass tens of milliseconds rather than a multi-second stall (RESEARCH §6.1).
- The prune transaction refreshes the cached count exactly, so `/health` never runs `COUNT(*)` on the writer (D-11).

## Deviations from Plan

### Execution-harness note (not a code deviation)

**1. [Harness] Executor session ended on provider quota after both commits**
- **Found during:** post-plan orchestration
- **Issue:** The 14-04 executor committed both tasks (`96fd692`, `b98779d`) and wrote the test file, then the session terminated with `Free usage limit reached` before writing `14-04-SUMMARY.md`.
- **Fix:** The orchestrator verified the committed artifacts, re-ran the Task 1 automated command and the full plan verification set, and authored this SUMMARY from that evidence. No source or test change was made.
- **Files modified:** none beyond the two committed tasks.
- **Verification:** Task 1 command printed exactly `retention 10 True True`; retention/store/API suites green.

No plan-intent deviations were found.

## Issues Encountered

- None in the implementation. `src/service/capture/store.py` is 498 lines, two lines under the 500-line repo cap; the next store change should extract retention SQL into a helper module rather than append.

## Test Evidence

- Task 1 automated: `retention 10 True True`.
- `.venv\Scripts\python.exe -m pytest tests/test_capture_retention.py tests/test_capture_store.py tests/test_capture_api.py -q -p no:cacheprovider` → **52 passed in 8.95s**.
- `.venv\Scripts\python.exe -m pytest tests/test_capture_retention.py tests/test_capture_store.py tests/test_capture_api.py tests/test_service_api.py -q -p no:cacheprovider` → **77 passed in 12.67s**.
- Named retention tests present: all eight (`test_row_cap_prunes_unlabeled_before_labeled`, `test_age_limit_prunes_old_rows`, `test_age_limit_applies_to_labeled_rows`, `test_prune_failure_does_not_raise_or_lose_insert`, `test_prune_is_idempotent`, `test_prune_refreshes_cached_row_count`, `test_age_cutoff_comes_from_config`, `test_prune_concurrent_with_writes`).

## Known Stubs

None. The label seed helper exists only to make retention observable before Phase 15 ships the operator label API; it is test-only and documented as the Phase 15 seam.

## Threat Flags

None beyond the plan's threat register. `T-14-10` (unbounded disk growth) is mitigated by row/age caps at every interval and at startup; `T-14-11` (label loss under row cap) is mitigated by unlabeled-first ordering; `T-14-SC` remains no-install.

## User Setup Required

None – stdlib-only, no new dependencies, no external services.

## Next Phase Readiness

- All four Phase 14 plans are implemented. The phase gates (aggregate, security, code review, regression, verifier) are next.
- Phase 15 can attach the label API to the existing `labels` table and FK without touching retention ordering.
- If retention SQL grows, extract it to a separate retention module; `store.py` has only two lines of headroom under the repo cap.

## Self-Check: PASSED

- Files exist: `src/service/capture/store.py`, `src/service/app.py`, `tests/test_capture_retention.py`, and this SUMMARY.
- Commits exist and are ancestors of `HEAD`: `96fd692`, `b98779d` (2 commits measured against `plan_head_before`).
- Retention suite: 8 passed; retention+store+API: 52 passed; with service API: 77 passed.
- No protected files changed (`tests/test_service_api.py`, `tests/test_streaming_pipeline.py`, `tests/test_container_integration.py`, `docker-compose.yml`).
