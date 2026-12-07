---
phase: "14"
slug: "scored-flow-capture-foundation"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-06"
---

# Phase 14 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Seeded from `14-RESEARCH.md` § Validation Architecture.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.2.2 (pinned in `requirements.txt`) |
| **Config file** | none — no `pytest.ini` / `pyproject.toml` / `setup.cfg`; root `tests/` discovery with repo root on `sys.path` |
| **Quick run command** | `.venv\Scripts\python.exe -m pytest tests/test_capture_store.py tests/test_capture_api.py tests/test_capture_retention.py -q -p no:cacheprovider` |
| **Full suite command** | `.venv\Scripts\python.exe -m pytest tests/ -q -p no:cacheprovider` |
| **Regression command** | `.venv\Scripts\python.exe -m pytest tests/test_service_api.py tests/test_container_integration.py -q -p no:cacheprovider` |
| **Estimated runtime** | quick ~25–30 s (session-scoped pipeline fixture); full suite ≈ existing suite + ~30 s |

**Model-load note:** a function-scoped `TestClient(app)` re-runs lifespan and reloads three joblib artifacts (~11 s each). `tests/test_capture_api.py` MUST use a session-scoped real pipeline fixture and monkeypatch `src.service.app.StreamingInferencePipeline` (recipe in `14-RESEARCH.md` § Fast-client recipe).

---

## Sampling Rate

- **After every task commit:** Run `.venv\Scripts\python.exe -m pytest tests/test_capture_store.py tests/test_capture_api.py tests/test_capture_retention.py -q -p no:cacheprovider`
- **After every plan wave:** Run the quick command plus `tests/test_service_api.py` (the two touched endpoints)
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

Task IDs are filled by the planner; the capability coverage below is binding.

| Requirement | Behavior | Test Type | Automated Command | File Exists | Status |
|-------------|----------|-----------|-------------------|-------------|--------|
| CAP-01 | Single `/predict` flow queryable by `flow_id` with all structured fields | integration | `pytest tests/test_capture_api.py::test_predict_single_flow_is_captured -x` | ❌ W0 | ⬜ pending |
| CAP-01 | Exactly 77 canonical features, correct order, values equal to model input | integration | `::test_capture_has_exactly_77_canonical_features` | ❌ W0 | ⬜ pending |
| CAP-01 | Every row of a batch is captured | integration | `::test_predict_batch_captures_every_flow` | ❌ W0 | ⬜ pending |
| CAP-01 | A `/stream` frame is captured | integration | `::test_stream_frame_is_captured` | ❌ W0 | ⬜ pending |
| CAP-01 | Re-score upserts: one row, new scores, `first_captured_at` unchanged | integration + unit | `tests/test_capture_store.py::test_rescore_upserts_without_duplicate_row` | ❌ W0 | ⬜ pending |
| CAP-02 | Fixture flow-id prefix auto-downgrades to `demo` | unit | `tests/test_capture_store.py::test_fixture_flow_id_auto_downgraded` | ❌ W0 | ⬜ pending |
| CAP-02 | All three RFC 5737 networks auto-downgrade | unit (parametrized) | `::test_testnet_ips_auto_downgraded` | ❌ W0 | ⬜ pending |
| CAP-02 | Declared `?source=demo` downgrades `/predict` | integration | `tests/test_capture_api.py::test_query_param_source_downgrades_predict` | ❌ W0 | ⬜ pending |
| CAP-02 | A `demo` server baseline cannot be promoted by a live declaration | integration | `::test_baseline_demo_cannot_be_promoted` | ❌ W0 | ⬜ pending |
| CAP-02 | `/stream` connect `?source=replay` cannot be promoted per frame | integration | `::test_stream_connection_source_cannot_be_promoted` | ❌ W0 | ⬜ pending |
| CAP-02 | Unknown source value fails closed to `demo` | unit | `tests/test_capture_store.py::test_unknown_source_value_fails_closed` | ❌ W0 | ⬜ pending |
| CAP-02 | Default eligible query returns only `live`; per-source counts exact | unit + integration | `::test_default_eligible_query_excludes_demo_and_replay` | ❌ W0 | ⬜ pending |
| CAP-03 | Store write failure: `/predict` still 200, failure counter increments | integration | `tests/test_capture_api.py::test_predict_survives_store_write_failure` | ❌ W0 | ⬜ pending |
| CAP-03 | Store write failure: `/stream` still emits the frame | integration | `::test_stream_survives_store_write_failure` | ❌ W0 | ⬜ pending |
| CAP-03 | Unopenable DB path disables capture but not the service | integration | `::test_unopenable_store_disables_capture_not_service` | ❌ W0 | ⬜ pending |
| CAP-03 | Capture failure never flips `/health` to degraded | integration | `::test_health_capture_failure_does_not_change_status` | ❌ W0 | ⬜ pending |
| CAP-04 | Exceeding the row cap prunes to the cap, unlabeled before labeled | unit | `tests/test_capture_retention.py::test_row_cap_prunes_unlabeled_before_labeled` | ❌ W0 | ⬜ pending |
| CAP-04 | Rows older than the age limit are removed | unit | `tests/test_capture_retention.py::test_age_limit_prunes_old_rows` | ❌ W0 | ⬜ pending |
| CAP-04 | A pruning error does not fail a prediction | unit + integration | `tests/test_capture_retention.py::test_prune_failure_does_not_raise_or_lose_insert` | ❌ W0 | ⬜ pending |
| CAP-04 | `/health` exposes row count and last write time | integration | `tests/test_capture_api.py::test_health_capture_block` | ❌ W0 | ⬜ pending |
| CAP-01..04 | Existing service contract unchanged | regression | `.venv\Scripts\python.exe -m pytest tests/test_service_api.py -q` | ✅ exists | ⬜ pending |
| CAP-02 | Capture env additions do not break packaging gates (compose file deliberately unmodified this phase) | regression | `.venv\Scripts\python.exe -m pytest tests/test_container_integration.py -q` | ✅ exists | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/conftest.py` — autouse `CAPTURE_DB_PATH` / `CAPTURE_PRUNE_INTERVAL` isolation so existing suites never write to `data/capture/`
- [ ] `tests/test_capture_store.py` — CAP-01 upsert, CAP-02 classifier/eligibility, CAP-03 wrapper (no FastAPI)
- [ ] `tests/test_capture_api.py` — endpoint hooks (REST + WS), `/health` surface, fault injection via `TestClient`
- [ ] `tests/test_capture_retention.py` — CAP-04 row-cap/age pruning, cascade, failure isolation, idempotency, concurrency
- [ ] No framework install needed; no new fixtures directory (reuse `tests/test_service_api.py` payloads)
- [ ] Must stay green with zero edits: `tests/test_service_api.py`, `tests/test_container_integration.py`

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| — | — | None — all phase behaviors have automated verification | — |

---

## Anti-Flake Rules (binding for the planner)

1. Never assert wall-clock ordering of two sub-microsecond writes — `captured_at` has µs precision; use `!=` when proving an update.
2. Never assert captured scores equal the JSON response exactly — use `abs=1e-5` (response rounds to 5 decimals).
3. Never assert a feature is non-zero — canonical-name lookup is strict.
4. Always build apps from `create_app()` in the capture API tests; the singleton `app` is shared and makes env mutation order-dependent.
5. On Windows, let the `with TestClient(...)` block exit (lifespan shutdown closes the store) before `tmp_path` cleanup.

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
