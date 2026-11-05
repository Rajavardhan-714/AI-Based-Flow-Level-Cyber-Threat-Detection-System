---
phase: "5"
slug: "multi-dataset-ingestion-schema-standardization"
status: complete
nyquist_compliant: true
wave_0_complete: true
created: "2026-11-04"
completed: "2026-11-05"
---

# Phase 5 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.2.2 |
| **Config file** | default pytest discovery / pyproject.toml |
| **Quick run command** | `.\.venv\Scripts\pytest tests/test_dataset_loaders.py tests/test_dataset_schemas.py -q` |
| **Full suite command** | `.\.venv\Scripts\pytest tests/test_dataset_schemas.py tests/test_dataset_loaders.py tests/test_audit_reproducibility.py -q` |
| **Estimated runtime** | ~9.5 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.\.venv\Scripts\pytest tests/test_dataset_loaders.py tests/test_dataset_schemas.py -q`
- **After every plan wave:** Run `.\.venv\Scripts\pytest tests/ -q`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | Fails When | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|------------|-------------|--------|
| 05-01-01 | 01 | 1 | XDAT-02, XDAT-01 | T-05-01 | Tracer schema and mock fixture valid for UNSW-NB15 | unit | `.\.venv\Scripts\pytest tests/test_dataset_schemas.py -k test_unsw_nb15_schema -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 05-01-02 | 01 | 1 | XDAT-02 | T-05-01 | All 4 YAML schema files exist and parse cleanly | unit | `.\.venv\Scripts\pytest tests/test_dataset_schemas.py -k test_schema_files_exist -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 05-01-03 | 01 | 1 | XDAT-01, XDAT-02 | T-05-02 | Mock generators produce schema-conforming frames | unit | `.\.venv\Scripts\pytest tests/test_dataset_schemas.py -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 05-02-01 | 02 | 2 | XDAT-01 | T-05-03 | Base loader implements 5-column contract & stratified subsampling | unit | `.\.venv\Scripts\pytest tests/test_dataset_loaders.py -k test_base_loader -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 05-02-02 | 02 | 2 | XDAT-01 | T-05-04 | Concrete loaders for UNSW-NB15 and CIC-IDS2018 sanitize quirks | unit | `.\.venv\Scripts\pytest tests/test_dataset_loaders.py -k "test_unsw or test_cic2018" -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 05-02-03 | 02 | 2 | XDAT-01 | T-05-04 | Concrete loaders for NSL-KDD and CICIOT2023 complete suite | unit | `.\.venv\Scripts\pytest tests/test_dataset_loaders.py -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 05-03-01 | 03 | 3 | XDAT-01 | T-05-05 | 70/15/15 stratified partitioner and SHA-256 audit logger | unit | `.\.venv\Scripts\pytest tests/test_audit_reproducibility.py -k test_splitter -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 05-03-02 | 03 | 3 | XDAT-01 | T-05-06 | Automated acquisition CLI supports public mirrors & mock mode | unit | `.\.venv\Scripts\pytest tests/test_audit_reproducibility.py -k test_downloader -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 05-03-03 | 03 | 3 | XDAT-01 | T-05-05 | End-to-end split reproducibility and SHA-256 audit verification | integration | `.\.venv\Scripts\pytest tests/test_audit_reproducibility.py -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `configs/dataset_schemas/` — 4 YAML specifications (`unsw_nb15.yaml`, `cic_ids2018.yaml`, `nsl_kdd.yaml`, `ciciot2023.yaml`)
- [x] `tests/fixtures/synthetic_datasets.py` — zero-network synthetic mock dataset generators
- [x] `tests/test_dataset_schemas.py` — schema integrity and fixture tests
- [x] `tests/test_dataset_loaders.py` — loader unit tests
- [x] `tests/test_audit_reproducibility.py` — split audit and reproducibility tests

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real Multi-GB Download Verification | XDAT-01 | Optional heavy network downloads | Run `python scripts/data/download_datasets.py --dataset unsw_nb15` to verify network mirror fetching when online |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify and `<fails_when>`
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 15s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-11-04 | completed 2026-11-05
