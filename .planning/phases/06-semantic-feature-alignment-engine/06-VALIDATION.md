---
phase: "6"
slug: "semantic-feature-alignment-engine"
status: complete
nyquist_compliant: true
wave_0_complete: true
created: "2026-11-05"
completed: "2026-11-05"
---

# Phase 6 — Validation Strategy: Semantic Feature Alignment Engine

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.2.2 |
| **Config file** | default discovery / pyproject.toml |
| **Quick run command** | `.\.venv\Scripts\pytest tests/test_feature_alignment_schemas.py tests/test_feature_aligner.py -q` |
| **Full suite command** | `.\.venv\Scripts\pytest tests/test_feature_alignment_schemas.py tests/test_feature_aligner.py tests/test_aligned_zeroshot.py -q` |
| **Estimated runtime** | ~11 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.\.venv\Scripts\pytest tests/test_feature_alignment_schemas.py tests/test_feature_aligner.py -q`
- **After every plan wave:** Run full Phase 6 test suite
- **Before phase sign-off:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | Fails When | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|------------|-------------|--------|
| 06-01-01 | 01 | 1 | ALIGN-01 | T-06-01 | Aligned feature ontology defined & UNSW-NB15 alignment spec valid | unit | `.\.venv\Scripts\pytest tests/test_feature_alignment_schemas.py -k test_unsw_alignment_schema -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 06-01-02 | 01 | 1 | ALIGN-01 | T-06-01 | Alignment YAML contracts for CIC-IDS2018, NSL-KDD, and CICIOT2023 exist & parse | unit | `.\.venv\Scripts\pytest tests/test_feature_alignment_schemas.py -k test_all_alignment_schemas_parse -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 06-01-03 | 01 | 1 | ALIGN-01 | T-06-02 | Alignment specs meet coverage thresholds (UNSW ≥35%, C18 ≥90%, KDD ≥25%, IoT ≥40%) | unit | `.\.venv\Scripts\pytest tests/test_feature_alignment_schemas.py -k test_coverage_thresholds -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 06-02-01 | 02 | 2 | ALIGN-02 | T-06-03 | Core FeatureAligner loads YAML contracts & preserves 5 standard metadata cols | unit | `.\.venv\Scripts\pytest tests/test_feature_aligner.py -k test_aligner_metadata_passthrough -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 06-02-02 | 02 | 2 | ALIGN-01, ALIGN-02 | T-06-04 | Formula evaluator & domain proxy rules execute safely without arbitrary code execution | unit | `.\.venv\Scripts\pytest tests/test_feature_aligner.py -k test_proxy_and_formula_derivation -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 06-02-03 | 02 | 2 | ALIGN-02 | T-06-05 | Imputation strategies & missingness boolean mask output correctly | unit | `.\.venv\Scripts\pytest tests/test_feature_aligner.py -k test_imputation_and_mask -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 06-03-01 | 03 | 3 | ALIGN-01, ALIGN-02 | T-06-06 | Zero-shot evaluation runner executes across all 4 aligned datasets | integration | `.\.venv\Scripts\pytest tests/test_aligned_zeroshot.py -k test_zeroshot_runner_execution -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 06-03-02 | 03 | 3 | ALIGN-01 | T-06-06 | Expanded feature alignment improves zero-shot F1 over raw 11-feature baseline | integration | `.\.venv\Scripts\pytest tests/test_aligned_zeroshot.py -k test_zeroshot_baseline_improvement -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |
| 06-03-03 | 03 | 3 | ALIGN-01, ALIGN-02 | T-06-06 | Reproducible benchmark table artifact produced and committed | integration | `.\.venv\Scripts\pytest tests/test_aligned_zeroshot.py -k test_benchmark_report_generation -v` | non-zero exit code or pytest test failure | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `configs/feature_alignments/` — 4 YAML alignment contracts (`unsw_nb15.yaml`, `cic_ids2018.yaml`, `nsl_kdd.yaml`, `ciciot2023.yaml`)
- [x] `src/features/feature_aligner.py` — reusable `FeatureAligner` class
- [x] `scripts/evaluate_aligned_zeroshot.py` — zero-shot cross-dataset evaluation runner
- [x] `tests/test_feature_alignment_schemas.py` — alignment schema unit tests
- [x] `tests/test_feature_aligner.py` — aligner engine unit tests
- [x] `tests/test_aligned_zeroshot.py` — zero-shot evaluation integration tests

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify and `<fails_when>`
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 15s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-11-05 | completed 2026-11-05
