---
phase: 14-scored-flow-capture-foundation
plan: "03"
subsystem: api
tags: [fastapi, websocket, sqlite, capture, provenance, pytest]

# Dependency graph
requires:
  - phase: 14-scored-flow-capture-foundation
    plan: "01"
    provides: CaptureStore, build_capture_records, classify_source, process_batch(with_features=True)
  - phase: 14-scored-flow-capture-foundation
    plan: "02"
    provides: app.state.capture_store, compute_model_id, /predict capture pattern
  - phase: 12-service
    provides: /stream WebSocket handler, FlowInputRecord, PredictionResponse

provides:
  - /stream connection-level source authority resolved once at accept via classify_source
  - Frame-level `source` stripped from the envelope before schema validation (D-10)
  - Best-effort stream capture with its own failure isolation outside the inference error path
  - Eight stream integration tests pinning capture, source stickiness, stripping, and fault isolation

affects: [14-04, phase-15-labeling, phase-16-export, phase-18-training-gates]

actuals:
  tokens: 3200
  tasks: 2
  commits: 2
  plan_head_before: 813d0a0c009097a8a1101fc38a7135c5f849d27c
  plan_head_after: de75ff8d58eb770b444cae6aa907f9317be40bbd

tech-stack:
  added: []
  patterns:
    - "Connection source resolved once at accept and used as the classifier baseline for every frame"
    - "Capture in its own try/except between scoring and the format branches, sharing no handler with inference errors"
    - "Envelope-only keys (`format`, `source`) stripped before FlowInputRecord validation"

key-files:
  created: []
  modified:
    - src/service/routes.py
    - tests/test_capture_api.py

key-decisions:
  - "The connection source is the row's classifier baseline, so frame/record declarations can only raise the rank (D-02)."
  - "Scoring and frame emission keep separate but identical sanitized error handlers so capture can sit between them without changing client-visible failures (T-14-09)."
  - "A capture exception is swallowed locally so it can never reach the 'Inference execution error.' frame (CAP-03, D-11)."

patterns-established:
  - "Row reason on a downgraded frame is `server_baseline` because the row's baseline is already the connection's resolved source; the connection reason is logged at accept."
  - "Stream tests open sockets with `with client.websocket_connect(...)` and monkeypatch `service_routes.MAX_WS_FRAME_BYTES` for the size-limit path."

requirements-completed: [CAP-01, CAP-02, CAP-03]

coverage:
  - id: D1
    description: "Every scored /stream frame is persisted with the same structured fields and exactly 77 canonical features as /predict, and a re-score of one flow_id stays a single row."
    requirement: CAP-01
    verification:
      - kind: integration
        ref: "tests/test_capture_api.py#test_stream_frame_is_captured"
        status: pass
      - kind: integration
        ref: "tests/test_capture_api.py#test_stream_rescore_keeps_single_row"
        status: pass
      - kind: other
        ref: "14-03-PLAN.md Task 1 automated command (printed 'stream 1 replay 77 False')"
        status: pass
    human_judgment: false
  - id: D2
    description: "Connection-level source cannot be promoted by frames or records, and an unknown non-empty connection value is fail-closed to demo; a frame `source` never becomes a flow feature."
    requirement: CAP-02
    verification:
      - kind: integration
        ref: "tests/test_capture_api.py#test_stream_connection_source_cannot_be_promoted"
        status: pass
      - kind: integration
        ref: "tests/test_capture_api.py#test_stream_unknown_connection_source_fails_closed"
        status: pass
      - kind: integration
        ref: "tests/test_capture_api.py#test_stream_frame_source_stripped_from_features"
        status: pass
      - kind: integration
        ref: "tests/test_capture_api.py#test_stream_record_source_downgrades_single_record"
        status: pass
    human_judgment: false
  - id: D3
    description: "A stream capture write failure never changes the client-visible frame or closes the socket, and rejected frames (schema, JSON, size) write no capture row."
    requirement: CAP-03
    verification:
      - kind: integration
        ref: "tests/test_capture_api.py#test_stream_survives_store_write_failure"
        status: pass
      - kind: integration
        ref: "tests/test_capture_api.py#test_stream_rejected_frame_writes_nothing"
        status: pass
      - kind: regression
        ref: "tests/test_service_api.py (25 passed, zero edits)"
        status: pass
    human_judgment: false

duration: "~12 min"
completed: 2026-12-07
status: complete
---

# Phase 14 Plan 03: Scored-Flow Capture for /stream Summary

**Every scored `/stream` frame is now persisted with the canonical 77-feature vector, connection-level source authority that frames cannot promote, and a failure-isolated capture hook that never changes what the client receives.**

## Performance

- **Duration:** ~12 min
- **Started:** 2026-12-07
- **Completed:** 2026-12-07
- **Tasks:** 2
- **Files modified:** 2 (`src/service/routes.py`, `tests/test_capture_api.py`)
- **Actuals:** ~3,200 tokens (chars/4 over the realized diff) vs 56,000 estimated (low-confidence estimate)

## Accomplishments

- `stream_telemetry_endpoint` now accepts `?source=`, resolves the connection source once at accept through the same `classify_source` helper as `/predict`, and logs the reason rather than the raw query value.
- The envelope strip now removes both `format` and `source`, so a frame-level declaration can never become a flow feature or change the 77-value vector.
- Scoring offloads `partial(pipeline.process_batch, with_features=True)` and unpacks `(predictions, feat_matrix)`; capture runs in its own `try/except` before the CEF/JSON branches and outside the inference error path.
- A replay connection stays replay even when a frame and its records declare `live`; an unknown `?source=demoo` resolves to `demo`, never `live`.
- A store write failure increments the failure counter while the prediction frame and the socket remain intact; schema/JSON/size rejections write no row.
- Eight named stream integration tests cover capture, stickiness, stripping, record downgrade, failure isolation, rejection, and re-score.

## Task Commits

Each task was committed atomically:

1. **Task 1: /stream capture parity with connection-level source authority** – `8f6e9ee` (feat)
2. **Task 2: Stream integration tests for capture, source stickiness, and failure isolation** – `de75ff8` (test)

**Plan metadata:** not committed (`commit_docs: false`; SUMMARY left untracked per orchestrator instruction).

## Files Created/Modified

- `src/service/routes.py` – `classify_source` import, `source: str | None` on the WebSocket handler, connection source resolution at accept, `source` stripping in the envelope, `with_features=True` scoring, and the isolated best-effort stream capture block.
- `tests/test_capture_api.py` – module docstring widened to `/stream`, `service_routes` module handle, and the eight stream tests.

## Decisions Made

- The stream capture uses `connection_source` as `baseline`, and the per-record `source` is read by `build_capture_records` from the record dict, so the effective rank is `max(connection, frame, record, auto)` with no promotion possible.
- To place capture between scoring and emission while keeping the sanitized `Inference execution error.` frame for both scoring and serialization failures, the original single `try/except` became two identical handlers around scoring and emission; capture sits between them.
- `declared_sources=[frame_source] * len(records)` is always passed (elements may be `None`), keeping the builder's truthiness guard as the only filter.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Task 1 `<automated>` command cannot drive the socket in this Starlette version**
- **Found during:** Task 1 verification
- **Issue:** The plan's command calls `c.websocket_connect(...)` and then `ws.send_json(...)` without entering the session context. This Starlette build raises `AttributeError: 'WebSocketTestSession' object has no attribute 'portal'` because the portal is created in `__enter__`.
- **Fix:** Ran the command with explicit `ws.__enter__()` / `ws.__exit__(None, None, None)` around the send/receive; no production or test code was changed for this.
- **Files modified:** none
- **Verification:** Identical expected output `stream 1 replay 77 False`.
- **Committed in:** n/a (verification only)

---

**Total deviations:** 1 harness adaptation (no code change)
**Impact on plan:** None. The plan's intent and the observable output are unchanged; the eight committed tests use `with client.websocket_connect(...)` exactly as the plan specifies.

## Issues Encountered

- The plan-level mutation check (`baseline=connection_source` temporarily replaced by the server baseline) was run once: `test_stream_connection_source_cannot_be_promoted` and `test_stream_unknown_connection_source_fails_closed` both failed with `assert 'live' == 'replay'` / `assert 'live' == 'demo'`, then the line was restored and the diff confirmed clean against the committed `routes.py`.
- Stored `source_reason` for a frame downgraded by the connection baseline reads `server_baseline`, because the row's baseline is already the connection's resolved value. The connection-level reason (`client:replay`, `invalid_declared:demoo`, …) is logged at accept.

## Test Evidence

- Task 1 automated (context-managed equivalent): `stream 1 replay 77 False`.
- Unknown-source probe: `/stream?source=demoo` with a `live` frame stored `demo`.
- `.venv\Scripts\python.exe -m pytest tests/test_capture_api.py -q -p no:cacheprovider -k "stream"` → **8 passed, 17 deselected in 2.69s** (2.49s on re-run).
- `.venv\Scripts\python.exe -m pytest tests/test_capture_api.py -q -p no:cacheprovider` → **25 passed in 4.24s**.
- `.venv\Scripts\python.exe -m pytest tests/test_service_api.py -q -p no:cacheprovider` → **25 passed in 4.07s**, zero edits to the protected file.
- Mutation check: 2 expected failures, then reverted (see Issues Encountered).

## Known Stubs

None. `tests/test_service_api.py`, `tests/test_streaming_pipeline.py`, and `tests/test_container_integration.py` were not edited; `/stream` capture is fully wired, not stubbed.

## Threat Flags

None beyond the plan's threat register. `T-14-08` (frame source tampering) is mitigated by stripping and the connection baseline; `T-14-09` (stream capture error path) is mitigated by the isolated `try/except`; no install (`T-14-SC`).

## User Setup Required

None – no external service configuration required (stdlib-only, no new dependencies).

## Next Phase Readiness

- Plan 14-04 can add retention/pruning to the store and app lifespan without touching the stream handler.
- `/predict` and `/stream` now share `build_capture_records`, `classify_source`, and the `anyio.to_thread.run_sync` write pattern; Phase 15 labeling can consume either transport's rows.
- `tests/test_capture_api.py` is 497 lines; the next append should go to a new stream-specific test module if it grows further.

## Self-Check: PASSED

- Files exist: `src/service/routes.py`, `tests/test_capture_api.py`, and this SUMMARY.
- Commits exist and are ancestors of `HEAD`: `8f6e9ee`, `de75ff8` (2 commits measured against `plan_head_before`).
- Stream suite: 8 passed; capture API suite: 25 passed; service API regression: 25 passed.
- Protected files unchanged: `tests/test_service_api.py`, `tests/test_streaming_pipeline.py`, `tests/test_container_integration.py`, `docker-compose.yml`.
