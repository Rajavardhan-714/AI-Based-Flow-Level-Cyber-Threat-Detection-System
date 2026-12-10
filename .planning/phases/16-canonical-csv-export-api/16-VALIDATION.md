---
phase: "16"
slug: "canonical-csv-export-api"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-08"
---

# Phase 16 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest (`testpaths = tests` in `pytest.ini`) |
| **Config file** | `pytest.ini` (`addopts = -p no:cov`) |
| **Quick run command** | `.\.venv\Scripts\python.exe -m pytest tests/test_capture_export_store.py tests/test_capture_export_api.py -v -p no:cov` |
| **Full suite command** | `.\.venv\Scripts\python.exe -m pytest tests/ -q -p no:cov` |
| **Estimated runtime** | ~15 seconds (quick), ~135 seconds (full) |

---

## Sampling Rate

- **After every task commit:** Run `.\.venv\Scripts\python.exe -m pytest tests/test_capture_export_store.py tests/test_capture_export_api.py -v -p no:cov`
- **After every plan wave:** Run `.\.venv\Scripts\python.exe -m pytest tests/test_capture_store.py tests/test_capture_api.py tests/test_capture_retention.py tests/test_capture_labels_store.py tests/test_capture_labels_api.py -q -p no:cov`
- **Before `/gsd-verify-work`:** Full suite (`.\.venv\Scripts\python.exe -m pytest tests/ -q -p no:cov`) must be green
- **Max feedback latency:** 20 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 16-01-01 | 01 | 1 | EXP-01, EXP-02, EXP-04 | T-16-01 | Read-only SQLite snapshot streaming via `fetchmany`, exact 95-col header, string-only formula neutralization | unit | `.\.venv\Scripts\python.exe -m pytest tests/test_capture_export_store.py -v -p no:cov` | ❌ W0 | ⬜ pending |
| 16-01-02 | 01 | 1 | EXP-01, EXP-02, EXP-03, EXP-04 | T-16-02 | `GET /capture/export.csv` gated (`409` on 0 eligible-labeled, `503` when disabled), `operator` + `live` only | integration | `.\.venv\Scripts\python.exe -m pytest tests/test_capture_export_api.py -v -p no:cov` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_capture_export_store.py` — unit tests for export header, protocol mapping, SQL eligibility/operator filtering, lazy batching, and formula-injection sanitization
- [ ] `tests/test_capture_export_api.py` — FastAPI `TestClient` integration tests for `GET /capture/export.csv` (`EXP-01`..`EXP-04`, `409`/`503` gates, `pandas.read_csv` round-trip)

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
