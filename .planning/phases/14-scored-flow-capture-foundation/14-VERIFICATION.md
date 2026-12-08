---
phase: 14-scored-flow-capture-foundation
verified: 2026-12-08T03:01:43Z
status: passed
score: 39/39 must-haves verified
covered_files: [
  ".planning/phases/14-scored-flow-capture-foundation/14-01-PLAN.md",
  ".planning/phases/14-scored-flow-capture-foundation/14-01-SUMMARY.md",
  ".planning/phases/14-scored-flow-capture-foundation/14-02-PLAN.md",
  ".planning/phases/14-scored-flow-capture-foundation/14-02-SUMMARY.md",
  ".planning/phases/14-scored-flow-capture-foundation/14-03-PLAN.md",
  ".planning/phases/14-scored-flow-capture-foundation/14-03-SUMMARY.md",
  ".planning/phases/14-scored-flow-capture-foundation/14-04-PLAN.md",
  ".planning/phases/14-scored-flow-capture-foundation/14-04-SUMMARY.md",
  "src/service/app.py",
  "src/service/capture/__init__.py",
  "src/service/capture/config.py",
  "src/service/capture/model_id.py",
  "src/service/capture/records.py",
  "src/service/capture/source.py",
  "src/service/capture/store.py",
  "src/service/routes.py",
  "src/service/schemas.py",
  "src/streaming/pipeline.py",
  "tests/conftest.py",
  "tests/test_capture_api.py",
  "tests/test_capture_retention.py",
  "tests/test_capture_store.py"
]
covered_digest: "v4:sha256:07fc05db3e9452dcc544d86ef21b679c58499f8e828ca4385b12b9e4d053e9fe"
behavior_unverified: 0
overrides_applied: 0
---

# Phase 14: Scored-Flow Capture Foundation Verification Report

**Phase Goal:** Durable, non-blocking capture of every scored flow with the canonical feature vector, model scores, provenance, and a retention policy.
**Verified:** 2026-12-08T03:01:43Z
**Status:** passed
**Re-verification:** No — initial verification

**Method:** Goal-backward, adversarial. No prior VERIFICATION.md existed (Step 0 → initial mode). ROADMAP success criteria were loaded as the non-negotiable contract; PLAN frontmatter truths were merged on top. Every SUMMARY claim was re-checked against the committed source and a fresh test run; the full suite, the capture/service suites, an independent field-completeness probe, a provenance probe, and a concurrent `/predict` + `/stream` probe were executed in this verification. `git log` confirms `f5a36da` (the `CAPTURE_DEMO_FLOW_PREFIXES` fix) is HEAD and that `tests/test_service_api.py`, `tests/test_streaming_pipeline.py`, and `tests/test_container_integration.py` were untouched by Phase 14.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | (14-01) A flow scored by `process_batch(..., with_features=True)` is persisted and readable by `get_flow(flow_id)` with flow_id, first_captured_at, captured_at, source, source_rank, source_reason, is_training_eligible, model_id, IPs, ports, protocol, timestamp, duration, xgb_prob, ueba_risk, fused_risk, is_threat, latency_ms, feature_count, feature_schema_hash | ✓ VERIFIED | `src/service/capture/store.py:31-75` schema; `:429-436` read surface; `records.py:108-224` builder; probe printed `keys True 77 77 1.5 1 2 6 2.5 3.3 live True` for every required field |
| 2 | (14-01) `get_flow` returns exactly 77 entries keyed in `CIC_IDS2017_ORDERED_FEATURES` order whose values equal the model-input matrix (abs=1e-6) | ✓ VERIFIED | `src/features/feature_aligner.py` import at `records.py:18,23`; `store.py:54` `CHECK (feature_count = 77)`; `store.py:422-424` canonical re-keying; `tests/test_capture_api.py:121-134`; `tests/test_capture_store.py:121-131` |
| 3 | (14-01) Re-scoring one flow_id leaves exactly one row; scores/model_id/captured_at are last-write, first_captured_at unchanged | ✓ VERIFIED | `store.py:84-110` `ON CONFLICT(flow_id) DO UPDATE` with `first_captured_at` absent; `tests/test_capture_store.py:102-118`; `tests/test_capture_api.py:228-245` |
| 4 | (14-01) An existing `labels` row survives a flow re-score (upsert never names labels) | ✓ VERIFIED | `_UPSERT_SQL` names only `flows` (`store.py:77-111`); `tests/test_capture_store.py:134-151` asserts label_source survives |
| 5 | (14-01) `classify_source` is rank-max and fail-closed (absent → baseline; live cannot beat demo baseline; unknown → demo; RFC 5737 either endpoint → demo; fixture prefix → demo) | ✓ VERIFIED | `src/service/capture/source.py:14-28,42-93`; `tests/test_capture_store.py:154-209`; `tests/test_capture_api.py:206-225` |
| 6 | (14-01) Multi-marker verdict is most-restrictive with deterministic reason precedence (baseline → client → auto:rfc5737 → auto:fixture_flow_id) | ✓ VERIFIED | `source.py:68-91` sequential overwrite; reason assertions `tests/test_capture_store.py:162,183,195` |
| 7 | (14-01) Empty batch writes zero rows; a non-77-value record is dropped with a warning while the rest of the batch is written | ✓ VERIFIED | `records.py:154-161`; `store.py:259-260`; `tests/test_capture_store.py:257-292` |
| 8 | (14-01) Row reads are ordered by `captured_at` then `flow_id` | ✓ VERIFIED | `store.py:114-117`; `tests/test_capture_store.py:228-240` |
| 9 | (14-01) Demo/replay rows are persisted and readable but excluded from `query_training_eligible`; `count_by_source` is exact | ✓ VERIFIED | `store.py:39,57,114-117,462-472`; `tests/test_capture_store.py:212-225` |
| 10 | (14-01) flow_id truncated to 256 and IPs to 64 at build time; no raw payload/extra client field stored | ✓ VERIFIED | `records.py:25-26,89-97,163-177`; explicit column list `store.py:77-83`; `tests/test_capture_store.py:295-327` |
| 11 | (14-01, backstop) Two threads calling `record_batch` concurrently neither raise nor duplicate or lose rows | ✓ VERIFIED | `store.py:263-274` lock+transaction; `tests/test_capture_store.py:330-358`; independent 6-thread transport probe below |
| 12 | (14-02) Lifespan attaches `app.state.capture_store`; construction failure or `CAPTURE_ENABLED=0` leaves it None, logs a warning, and never changes `app.state.ready` | ✓ VERIFIED | `src/service/app.py:79-102`; `tests/test_capture_api.py:266-292` (unopenable + disabled) |
| 13 | (14-02) `compute_model_id` is stable for unchanged bytes and changes on artifact bytes, artifact name, fusion_method, or threshold; `CAPTURE_MODEL_ID` overrides; computed once at startup | ✓ VERIFIED | `src/service/capture/model_id.py:36-48`; computed once at `app.py:85-97`; routes reuse `store.model_id` (`routes.py:221,417`); probe printed `modelid True True True True release-7 True 19` |
| 14 | (14-02) `POST /predict` persists single, batch, and every `format=standard|cef|json|siem` request with the canonical vector and structured fields | ✓ VERIFIED | `routes.py:187-190,213-228` (capture before format branches); `tests/test_capture_api.py:105-118,137-161` |
| 15 | (14-02) `?source=demo` downgrades the request; a per-record `source` downgrades only that record; an unknown `?source` degrades to demo without 422 | ✓ VERIFIED | `routes.py:138` (no `pattern`), `:223`; `source.py:71-83`; `tests/test_capture_api.py:164-186` |
| 16 | (14-02) A live declaration under a demo baseline, or TEST-NET endpoints declaring live, store demo (server authority) | ✓ VERIFIED | `routes.py:155` baseline ceiling; `source.py:85-87`; `tests/test_capture_api.py:206-225` |
| 17 | (14-02) Re-scoring through `/predict` leaves one row and never clears a label | ✓ VERIFIED | `tests/test_capture_api.py:228-245`; label-safety of the identical SQL proven at `tests/test_capture_store.py:134-151` |
| 18 | (14-02) Repeated `/predict` is idempotent at the store and each failed capture attempt increments `failure_count` by exactly one | ✓ VERIFIED | `store.py:288-296` (one increment per caught write); `tests/test_capture_api.py:248-263`; probe `failure_count 0` on healthy path |
| 19 | (14-02) `/health` returns 200 with the unchanged five fields plus a non-null `capture` block `{enabled,last_write_at,failure_count,row_count}` | ✓ VERIFIED | `routes.py:99-118`; `schemas.py:121-127,138`; `tests/test_capture_api.py:295-315,352-363` |
| 20 | (14-02) When `ready` is False, `/health` still returns 503 with `detail.capture` present and `detail.status == degraded` | ✓ VERIFIED | `routes.py:120-124`; `tests/test_capture_api.py:337-349` |
| 21 | (14-02) Store write failure during `/predict` returns 200 with identical response keys and increments `failure_count`; absent/disabled store yields exactly the disabled block while `/predict` and `/health` succeed | ✓ VERIFIED | `routes.py:213-228,101-109`; `tests/test_capture_api.py:248-292` |
| 22 | (14-02) `failure_count` is monotonic and never decremented; `last_write_at` advances only after a successful commit | ✓ VERIFIED | `store.py:275` (after COMMIT), `:295` (increment only); `tests/test_capture_store.py:243-262`; `tests/test_capture_api.py:457-477` |
| 23 | (14-02, backstop) The `/predict` capture write runs only via `anyio.to_thread.run_sync` (no sqlite3 on the event loop) and concurrent requests serialize on the store lock without deadlock | ✓ VERIFIED | `routes.py:226`; probe: 12 concurrent `/predict` → 12×200, 0 errors, no deadlock |
| 24 | (14-03) A scored `/stream` frame is persisted with the same structured fields and exactly 77 canonical features as `/predict` | ✓ VERIFIED | `routes.py:392-422`; `tests/test_capture_api.py:379-395` |
| 25 | (14-03) A `?source=replay` connection cannot be promoted by a later frame or record declaring live | ✓ VERIFIED | `routes.py:275-281` connection source as baseline; `tests/test_capture_api.py:398-411` |
| 26 | (14-03) An unknown non-empty `?source` on `/stream` is fail-closed to demo through the same helper | ✓ VERIFIED | `routes.py:275-281`; `tests/test_capture_api.py:414-422` |
| 27 | (14-03) A frame-level `source` key is stripped before normalization and never becomes a feature | ✓ VERIFIED | `routes.py:324,339-342`; `tests/test_capture_api.py:425-436` |
| 28 | (14-03) Multi-signal sources resolve to the most restrictive with deterministic reason | ✓ VERIFIED | `records.py:179-195`; `tests/test_capture_api.py:439-454` (connection + record) |
| 29 | (14-03) A store write failure still sends the same frame and keeps the socket open; capture errors never reach the inference error handler | ✓ VERIFIED | `routes.py:404-424` separate try/except; `tests/test_capture_api.py:457-477` |
| 30 | (14-03) Malformed-JSON / schema-invalid / oversized frames are rejected with their existing error frame and write no row | ✓ VERIFIED | `routes.py:297-321,346-390`; `tests/test_capture_api.py:480-493` |
| 31 | (14-03) Re-sending one flow_id in two frames leaves exactly one row | ✓ VERIFIED | `tests/test_capture_api.py:496-514` |
| 32 | (14-03, backstop) Concurrent stream frames from two clients plus a concurrent `/predict` write serialize on the store lock without deadlock or dropped rows | ✓ VERIFIED | Probe: 2 WS clients × 3 frames + 4 threads × 3 `/predict`, `CAPTURE_PRUNE_INTERVAL=2`; 12×200, 6 frames received, 0 errors, 15 distinct rows (18 requests incl. 3 intentional re-scores), `failure_count=0` |
| 33 | (14-04) `CAPTURE_MAX_ROWS=N` converges to exactly N, deleting oldest unlabeled before any labeled row | ✓ VERIFIED | `store.py:130-137,340-364`; `tests/test_capture_retention.py:108-134` (labeled rows are the oldest and survive) |
| 34 | (14-04) Rows older than `CAPTURE_MAX_AGE_DAYS` are deleted regardless of label state; cutoff derives from config | ✓ VERIFIED | `store.py:326-338`; `tests/test_capture_retention.py:137-178,241-254` |
| 35 | (14-04) Pruning runs after the insert commit, in its own transaction, once per interval; a prune failure cannot roll back the insert, raise to the caller, or bump `failure_count` | ✓ VERIFIED | `store.py:276-286,300-378`; `tests/test_capture_retention.py:181-196` |
| 36 | (14-04) Running prune twice on unchanged data deletes nothing the second time | ✓ VERIFIED | `tests/test_capture_retention.py:199-217` |
| 37 | (14-04) `count()` and `health_snapshot()["row_count"]` agree after startup and every prune; prune never clobbers `last_write_at` | ✓ VERIFIED | `store.py:200,366-370,474-481`; `tests/test_capture_retention.py:220-238` |
| 38 | (14-04) Pruned rows are hard-deleted and labels disappear via `ON DELETE CASCADE`; no archive table/flag | ✓ VERIFIED | `store.py:61-69` FK cascade; `tests/test_capture_retention.py:158-178`; schema has no archive/soft-delete column (`store.py:31-75`) |
| 39 | (14-04, backstop) A prune running while another thread inserts leaves both correct with bounded overshoot | ✓ VERIFIED | `store.py` lock discipline; `tests/test_capture_retention.py:257-289`; probe ran prunes (`interval=2`) during 18 concurrent transport writes with no error |

**Score:** 39/39 truths verified (0 present, behavior-unverified)

**Score (presence vs. behavior):** every behavior-dependent truth (idempotent upsert, label survival, eligibility filtering, failure isolation, retention ordering/idempotency/cascade, concurrency) is backed by a passing test or a directly observed probe; no truth rests on symbol presence alone.

### Deferred Items

Items intentionally delivered later; not gaps — the Phase 14 contract is already satisfied server-side.

| # | Item | Addressed In | Evidence |
|---|------|-------------|----------|
| 1 | The literal "default export query" that consumes eligibility (CAP-02 acceptance wording) | Phase 16 (EXP-01..EXP-04) | ROADMAP Phase 16: "Stream a training-ready, canonical-schema CSV of confirmed-labeled, non-demo flows". Phase 14 already provides the server-side gate: `CaptureStore.query_training_eligible()` + `CHECK (is_training_eligible = (source = 'live'))` |
| 2 | Operator label API that writes the `labels` table (label survival currently proven via a documented test seam) | Phase 15 (LBL-01..LBL-04) | ROADMAP Phase 15 "Operator Triage & Labeling API"; `tests/test_capture_store.py:88-99` and `tests/test_capture_retention.py:81-93` are documented Phase 15 seams |

### Required Artifacts

| Artifact | Expected | Status | Details |
| -------- | -------- | ------ | ------- |
| `src/service/capture/__init__.py` | Package re-exports | ✓ VERIFIED | 23 lines; re-exports config/store/records/source/model_id (`:10-23`) |
| `src/service/capture/config.py` | Env-driven `CaptureConfig` + `env_positive_int` | ✓ VERIFIED | 122 lines; defaults 100000/30/500, safe degradation, mkdir only when enabled (`:21-122`) |
| `src/service/capture/source.py` | Fail-closed rank-max classifier | ✓ VERIFIED | 93 lines; RFC 5737 + fixture prefixes, no RFC1918/loopback (`:14-93`) |
| `src/service/capture/records.py` | Canonical record builder | ✓ VERIFIED | 224 lines; canonical FEATURE_NAMES, truncation, non-77 drop (`:23-224`) |
| `src/service/capture/store.py` | SQLite store (schema, upsert, reads, retention) | ✓ VERIFIED | 498 lines (2 under repo cap); WAL, CHECK constraints, idempotent upsert, isolated prune |
| `src/service/capture/model_id.py` | Byte-derived provenance id | ✓ VERIFIED | 48 lines; sha256 of artifact bytes + fusion method/threshold (`:36-48`) |
| `src/service/app.py` | Lifespan attach/prune/close | ✓ VERIFIED | 156 lines; store attach isolated from readiness (`:79-111`), close on shutdown (`:117-123`) |
| `src/service/routes.py` | `/predict` + `/stream` hooks, `/health` capture block | ✓ VERIFIED | 446 lines; both hooks offload with `anyio.to_thread.run_sync`; capture outside response/error paths |
| `src/service/schemas.py` | Additive `CaptureHealth` on `HealthResponse` | ✓ VERIFIED | 139 lines; `capture: CaptureHealth | None = None` keeps five-field constructor valid (`:121-138`) |
| `src/streaming/pipeline.py` | `process_batch(..., with_features=True)` + `artifact_paths` | ✓ VERIFIED | 294 lines; tuple return and (0,77) empty shape (`:151-172,264-266`); artifact paths (`:118-122`) |
| `tests/conftest.py` | Repo-wide capture env isolation | ✓ VERIFIED | Autouse fixture points DB at `tmp_path` (`:17-24`); `capture_store` fixture closes in teardown |
| `tests/test_capture_store.py` | 14 store/classifier unit tests | ✓ VERIFIED | 358 lines; 19 cases with RFC 5737 parametrization; no FastAPI import |
| `tests/test_capture_api.py` | 25 integration tests incl. fix test | ✓ VERIFIED | 514 lines; includes `test_configured_demo_prefixes_are_applied` (`:189-203`) |
| `tests/test_capture_retention.py` | 8 retention tests | ✓ VERIFIED | 289 lines; ordering, age, cascade, failure, idempotency, config, concurrency |

### Key Link Verification

| From | To | Via | Status | Details |
| ---- | -- | --- | ------ | ------- |
| `routes.py predict_flows` | `store.record_batch_best_effort` | `build_capture_records` + `anyio.to_thread.run_sync` | ✓ WIRED | `routes.py:213-228`; rows built before format branches; `prefixes=store.config.demo_prefixes` (`:224`) |
| `routes.py stream_telemetry_endpoint` | `store.record_batch_best_effort` | connection source baseline + frame/record declarations | ✓ WIRED | `routes.py:275-281,407-424`; `prefixes=` (`:420`); separate try/except from inference |
| `app.py lifespan` | `CaptureStore` | `compute_model_id(pipeline.artifact_paths, fusion_method, threshold)` | ✓ WIRED | `app.py:80-99`; startup `prune_now()` (`:106-111`); close on shutdown (`:117-123`) |
| `pipeline.process_batch` | `build_capture_records` | `(predictions, feat_matrix)` tuple, features never recomputed | ✓ WIRED | `pipeline.py:177,264-266`; `records.py:142` consumes matrix |
| `feature_aligner.CIC_IDS2017_ORDERED_FEATURES` | `CaptureStore.feature_names` | `records.FEATURE_NAMES` | ✓ WIRED | `records.py:18,23`; `store.py:20-24,159,173-174` |
| `store.record_batch` | `_prune` | post-commit write counter | ✓ WIRED | `store.py:276-286`; `_prune` never shares the insert transaction |
| `tests/conftest.py` isolation | every `TestClient(app)` suite | autouse `CAPTURE_DB_PATH`/`CAPTURE_PRUNE_INTERVAL` override | ✓ WIRED | `tests/conftest.py:17-24`; full suite leaves no repo `data/capture` |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
| -------- | ------------- | ------ | ------------------ | ------ |
| `POST /predict` response | `prediction_responses` | `pipeline.process_batch` over real models (`routes.py:187-209`) | Yes | ✓ FLOWING |
| `flows.features_json` | 77-value matrix | `StreamFeatureNormalizer.to_feature_matrix` (`pipeline.py:177`) | Yes | ✓ FLOWING |
| `flows` row fields | `raw_predictions` (raw floats, not rounded) | `StreamPrediction` objects (`records.py:209-218`) | Yes | ✓ FLOWING |
| `GET /health capture` | `health_snapshot()` counters | live store state (`routes.py:104`, `store.py:474-481`) | Yes (cached by design, see Info) | ✓ FLOWING |
| `CaptureStore.get_flow` | feature dict + columns | read-only SQLite reader (`store.py:229-245,429-436`) | Yes | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
| -------- | ------- | ------ | ------ |
| Full regression suite | `python -m pytest tests/ -q -p no:cacheprovider` | `272 passed, 2 skipped in 95.46s` | ✓ PASS |
| Capture + service suites | `python -m pytest tests/test_capture_store.py tests/test_capture_api.py tests/test_capture_retention.py tests/test_service_api.py -q` | `78 passed in 10.68s` | ✓ PASS |
| Required-field completeness + 77 features | inline probe against a real `CaptureStore` + `build_capture_records` | `keys True 77 77 1.5 1 2 6 2.5 3.3 live True` | ✓ PASS |
| Provenance byte/method/threshold sensitivity + override | inline `compute_model_id` probe | `modelid True True True True release-7 True 19` | ✓ PASS |
| Concurrent `/predict` + `/stream` writes with active pruning | inline 6-thread `TestClient` probe (`CAPTURE_PRUNE_INTERVAL=2`) | `12×200`, `6×[1]` frames, `errors []`, 15 distinct rows (18 requests incl. 3 re-scores), `failure_count 0` | ✓ PASS |
| Debt-marker scan over all covered files | `Select-String TBD|FIXME|XXX|TODO|HACK|PLACEHOLDER` | no matches | ✓ PASS |

### Probe Execution

| Probe | Command | Result | Status |
| ----- | ------- | ------ | ------ |
| None declared | — | No `scripts/*/tests/probe-*.sh` and no probe reference in any Phase 14 PLAN/SUMMARY | N/A |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
| ----------- | ---------- | ----------- | ------ | -------- |
| CAP-01 | 14-01, 14-02, 14-03 | Persist every scored flow from `/predict` and `/stream` to durable SQLite with all fields and the canonical 77-feature vector; idempotent by flow_id | ✓ SATISFIED | `store.py:31-111,429-436`; `records.py:23,108-224`; `routes.py:213-228,407-424`; `pipeline.py:151-172`; tests `test_capture_api.py:105-161,228-245,379-395,496-514`; field probe |
| CAP-02 | 14-01, 14-02, 14-03 | Record server-authoritative `source` (live/demo/replay); demo/replay excluded from training-eligible data by default; client flags cannot promote | ✓ SATISFIED | `source.py:14-93`; `records.py:205`; DB `CHECK (is_training_eligible = (source = 'live'))` `store.py:57`; `query_training_eligible` `store.py:114-117`; tests `test_capture_store.py:154-225`; `test_capture_api.py:164-225,398-454` |
| CAP-03 | 14-02, 14-03 | Capture never blocks or fails inference; store errors caught/logged/counted; `/predict` and `/stream` responses remain successful and unchanged | ✓ SATISFIED | `store.py:288-296`; `routes.py:213-228,404-424`; tests `test_capture_api.py:248-292,457-477`; health stays healthy on capture failure (`:318-334`); concurrency probe |
| CAP-04 | 14-04 | Configurable retention (`CAPTURE_MAX_ROWS`, `CAPTURE_MAX_AGE_DAYS`) prunes oldest opportunistically without blocking requests; row counts exposed | ✓ SATISFIED | `store.py:121-145,300-378`; `config.py:21-24,102-111`; `app.py:104-111`; tests `test_capture_retention.py:108-289` |

**Orphaned requirements:** None. `REQUIREMENTS.md:131` maps CAP-01..CAP-04 to Phase 14, and all four IDs are declared in plan frontmatter (`14-01` CAP-01/02, `14-02` CAP-01/02/03, `14-03` CAP-01/02/03, `14-04` CAP-04).

### Success Criteria Verdicts

| # | ROADMAP Success Criterion | Verdict | Evidence |
|---|---------------------------|---------|----------|
| 1 | A scored flow from `/predict` (and `/stream`) is queryable by `flow_id` with all required fields and exactly 77 canonical features | ✓ VERIFIED | `tests/test_capture_api.py:105-134` (predict) and `:379-395` (stream) assert field presence, 77 keys, canonical order, matrix equality; `store.py:54` CHECK; field probe printed `keys True 77 77` |
| 2 | Demo/replay flows are stored but excluded from training-eligible data by default, server-side | ✓ VERIFIED | Classification and eligibility are server-derived (`source.py:42-93`, `records.py:205`), DB-enforced (`store.py:57`), and filtered by default (`store.py:114-117`); tests `test_capture_store.py:212-225`, `test_capture_api.py:164-186,398-411`; configured-prefix fix test `test_capture_api.py:189-203` |
| 3 | With the store forced to fail, `/predict` and `/stream` still succeed unchanged | ✓ VERIFIED | `routes.py:213-228,404-424` isolate capture; `store.py:288-296` swallows and counts; tests `test_capture_api.py:248-263` (200 + same keys), `:457-477` (frame unchanged, socket usable), `:266-276` (unopenable store) |
| 4 | Exceeding the retention cap or age limit prunes old rows to bounds | ✓ VERIFIED | `store.py:316-378`; `tests/test_capture_retention.py:108-134` (cap 10 from 15), `:137-178` (age), `:199-217` (idempotent), `:241-254` (config-derived age), `:257-289` (concurrent) |

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
| ---- | ---- | ------- | -------- | ------ |
| `src/service/capture/store.py` | 186, 369 | `_last_prune_at` is assigned but never read (IN-01) | ℹ️ Info | No behavioral impact; recorded `open` in `14-REVIEW-DISPOSITION.md` for the Phase 15 store touch |
| `src/service/capture/store.py` | 249-286 | `record_batch` returns submitted rows (`len(batch)`), not distinct rows upserted (IN-02) | ℹ️ Info | No caller consumes the value; recorded `open` in `14-REVIEW-DISPOSITION.md` |
| `src/service/routes.py` | 104-109 | `/health` reports the cached `row_count` (startup/prune-refreshed), not a live `COUNT(*)` | ℹ️ Info | Intentional per D-11 (no COUNT on the health path); exact counts are available via `CaptureStore.count()`. Not a must-have miss |
| `src/service/capture/store.py` | 341, 367 | `_prune` runs `COUNT(*)` on the writer inside the prune transaction, which is reachable from the `/predict` write path | ℹ️ Info | Matches the 14-04 plan's explicit action ("refresh `_row_count` with an exact `COUNT(*)` inside the prune transaction") and is bounded to once per `CAPTURE_PRUNE_INTERVAL`; no COUNT on `/health` |
| `tests/conftest.py` | 17-24 | Autouse isolation does not clear `CAPTURE_DEMO_FLOW_PREFIXES` / `CAPTURE_MAX_ROWS` / `CAPTURE_MAX_AGE_DAYS` from the ambient environment | ℹ️ Info | Only a developer-environment robustness nit; DB-path isolation (the stated must-have) is enforced and the full suite is green |
| `src/service/routes.py` | 226 | Capture write is awaited inside the request (bounded by `busy_timeout`, offloaded to a worker thread) | ℹ️ Info | "Non-blocking" is met in the contract sense (never fails, never on the event loop, never alters the body); a slow disk can add bounded latency. Intended design in 14-RESEARCH/14-SECURITY T-14-07 |

No debt markers (`TBD`/`FIXME`/`XXX`/`TODO`) exist in any covered file.

### Human Verification Required

None. All four ROADMAP success criteria and all 39 plan must-haves are backed by passing automated tests or directly observed probes.

### Gaps Summary

No gaps. The phase goal is achieved in the committed code:

- Durable capture is real on both transports: `/predict` and `/stream` rows land in WAL-mode SQLite and read back by `flow_id` with every required structured field and exactly 77 canonical features, values equal to the model-input matrix (`routes.py:187-228,392-424`, `store.py:31-111,429-436`, `records.py:108-224`).
- Source authority is server-side and fail-closed: a client declaration can only downgrade, unknown values and RFC 5737 endpoints fail closed to demo, and the database CHECK constraint makes a stored demo/replay row ineligible by construction (`source.py:42-93`, `store.py:57`, `records.py:205`). The code-review warning (WR-01: configured demo prefixes never applied) is genuinely fixed in `f5a36da` and pinned by a passing test.
- Failure isolation holds: forcing the store to fail leaves `/predict` at 200 with an unchanged body and `/stream` emitting unchanged frames on a live socket, with `failure_count` incremented and `/health` still healthy.
- Retention is bounded and observable: row cap and age cap prune oldest-unlabeled-first, hard-delete with label cascade, refresh the cached count inside the prune transaction, and are idempotent and concurrency-safe.

Two non-blocking observations are worth carrying forward: `/health`'s `row_count` is intentionally cached (D-11), and the two open Info findings from code review (`IN-01`, `IN-02`) are recorded but harmless.

---

_Verified: 2026-12-08T03:01:43Z_
_Verifier: the agent (gsd-verifier)_
