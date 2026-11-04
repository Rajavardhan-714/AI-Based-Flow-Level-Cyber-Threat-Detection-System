---
phase: "5"
slug: "multi-dataset-ingestion-schema-standardization"
status: draft
nyquist_compliant: true
wave_0_complete: false
created: "2026-11-04"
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
| **Full suite command** | `.\.venv\Scripts\pytest tests/ -q` |
| **Estimated runtime** | ~8 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.\.venv\Scripts\pytest tests/test_dataset_loaders.py tests/test_dataset_schemas.py -q`
- **After every plan wave:** Run `.\.venv\Scripts\pytest tests/ -q`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 05-01-01 | 01 | 1 | XDAT-02 | T-05-01 | YAML schema contracts valid | unit | `.\.venv\Scripts\pytest tests/test_dataset_schemas.py::test_schema_yaml_integrity -v` | ❌ W0 | ⬜ pending |
| 05-01-02 | 01 | 1 | XDAT-01 | T-05-02 | Mock fixture generators produce valid test frames | unit | `.\.venv\Scripts\pytest tests/test_dataset_loaders.py::test_mock_fixture_execution -v` | ❌ W0 | ⬜ pending |
| 05-02-01 | 02 | 2 | XDAT-01 | T-05-03 | Ingestion emits 5 standard metadata columns | unit | `.\.venv\Scripts\pytest tests/test_dataset_loaders.py::test_loader_standard_metadata -v` | ❌ W0 | ⬜ pending |
| 05-02-02 | 02 | 2 | XDAT-01 | T-05-04 | Stratified subsampling protects rare classes | unit | `.\.venv\Scripts\pytest tests/test_dataset_loaders.py::test_stratified_subsampling_rare_class_preservation -v` | ❌ W0 | ⬜ pending |
| 05-03-01 | 03 | 3 | XDAT-01 | T-05-05 | 70/15/15 stratified partitioning & SHA-256 audit | integration | `.\.venv\Scripts\pytest tests/test_audit_reproducibility.py::test_70_15_15_split_audit -v` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `configs/dataset_schemas/` — 4 YAML specifications (`unsw_nb15.yaml`, `cic_ids2018.yaml`, `nsl_kdd.yaml`, `ciciot2023.yaml`)
- [ ] `tests/fixtures/synthetic_datasets.py` — zero-network synthetic mock dataset generators
- [ ] `tests/test_dataset_loaders.py` — loader unit tests
- [ ] `tests/test_dataset_schemas.py` — schema integrity tests
- [ ] `tests/test_audit_reproducibility.py` — split audit tests

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real Multi-GB Download Verification | XDAT-01 | Optional heavy network downloads | Run `python scripts/data/download_datasets.py --dataset unsw_nb15` to verify network mirror fetching when online |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 15s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-11-04
