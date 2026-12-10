---
phase: "15"
slug: "operator-triage-labeling-api"
# status lifecycle: draft (seeded by plan-phase) → validated (set by validate-phase §6)
# audit-milestone §5.5 distinguishes NOT-VALIDATED (draft) from PARTIAL (validated + nyquist_compliant: false) (#2117)
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-08"
---

# Phase 15 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest (existing repo suite; `testpaths = tests` in `pytest.ini`) |
| **Config file** | `pytest.ini` (`addopts = -p no:cov`) |
| **Quick run command** | `.\.venv\Scripts\python.exe -m pytest tests/test_capture_labels_store.py tests/test_capture_labels_api.py -v -p no:cov` |
| **Full suite command** | `.\.venv\Scripts\python.exe -m pytest tests/ -q -p no:cov` |
| **Estimated runtime** | ~15 seconds (quick), ~60 seconds (full) |

---

## Sampling Rate

- **After every task commit:** Run `.\.venv\Scripts\python.exe -m pytest tests/test_capture_labels_store.py tests/test_capture_labels_api.py -v -p no:cov`
- **After every plan wave:** Run `.\.venv\Scripts\python.exe -m pytest tests/test_capture_store.py tests/test_capture_api.py tests/test_capture_retention.py tests/test_service_api.py -q -p no:cov`
- **Before `/gsd-verify-work`:** Full suite (`.\.venv\Scripts\python.exe -m pytest tests/ -q -p no:cov`) must be green
- **Max feedback latency:** 20 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 15-01-01 | 01 | 1 | LBL-01, LBL-02, LBL-03 | T-15-01 | Parameterized SQL (`?`), `label_source = 'operator'` literal, clock-injected `labeled_at`, atomic `BEGIN IMMEDIATE` | unit | `.\.venv\Scripts\python.exe -m pytest tests/test_capture_labels_store.py -v -p no:cov` | ❌ W0 | ⬜ pending |
| 15-01-02 | 01 | 1 | LBL-04 | T-15-02 | Read-only snapshot transaction for exact status counts (`captured`, `labeled`, `unlabeled`, `eligible`, `eligible_labeled`, `per_category`, `excluded`) | unit | `.\.venv\Scripts\python.exe -m pytest tests/test_capture_labels_store.py -v -p no:cov` | ❌ W0 | ⬜ pending |
| 15-02-01 | 02 | 2 | LBL-01, LBL-02, LBL-03 | T-15-03 | Pydantic `extra="forbid"`, 8-category `Literal`, binary/category cross-validator rejects invalid input with 422 before DB write; 503 when disabled | integration | `.\.venv\Scripts\python.exe -m pytest tests/test_capture_labels_api.py -v -p no:cov` | ❌ W0 | ⬜ pending |
| 15-02-02 | 02 | 2 | LBL-04 | T-15-04 | `GET /capture/stats` returns exact counts with demo/replay excluded from `eligible_labeled` and `per_category`; 503 when disabled | integration | `.\.venv\Scripts\python.exe -m pytest tests/test_capture_labels_api.py -v -p no:cov` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_capture_labels_store.py` — unit tests for `apply_labels`, `get_label`, `label_status`, clock-injected relabeling, and prune cascade interaction
- [ ] `tests/test_capture_labels_api.py` — FastAPI `TestClient` integration tests for `POST /capture/labels` and `GET /capture/stats` (LBL-01..LBL-04, 422/404/503, no-write invariants)

*Existing `pytest` infrastructure and `tests/conftest.py` isolation fixtures cover all phase requirements.*

---

## Manual-Only Verifications

*All phase behaviors have automated verification.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 20s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
