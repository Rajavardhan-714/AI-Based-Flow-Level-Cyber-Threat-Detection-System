---
phase: "9"
slug: "multi-dataset-generalization-benchmark-evaluation-synthesis"
status: draft
nyquist_compliant: true
wave_0_complete: false
created: "2026-11-06"
---

# Phase 9 — Validation Strategy: Multi-Dataset Generalization Benchmark & Evaluation Synthesis

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.2.2 |
| **Config file** | default discovery / pyproject.toml |
| **Quick run command** | `.\.venv\Scripts\python.exe -m pytest tests/test_generalization_synthesis.py -k "not test_live" -q` |
| **Full suite command** | `.\.venv\Scripts\python.exe -m pytest tests/test_generalization_synthesis.py -q` |
| **Estimated runtime** | ~4 seconds |

---

## Sampling Rate

- **After every task commit:** Run quick test suite (`tests/test_generalization_synthesis.py`)
- **After every plan wave:** Run full Phase 9 test suite
- **Before phase sign-off:** Full suite must be green
- **Max feedback latency:** 5 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | Fails When | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|------------|-------------|--------|
| 09-01-01 | 01 | 1 | BENCH-01 | T-09-01 | Benchmark cache loader parses Phase 6, 7, and 8 JSON records without schema mismatch or KeyError | unit | `.\.venv\Scripts\python.exe -m pytest tests/test_generalization_synthesis.py -k test_benchmark_cache_loader -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |
| 09-01-02 | 01 | 1 | BENCH-01 | T-09-01 | Consolidated comparative matrix joins all 4 datasets across 3 paradigms + baseline v1.0 on F1, PR-AUC, ROC-AUC, Precision, and Recall | unit | `.\.venv\Scripts\python.exe -m pytest tests/test_generalization_synthesis.py -k test_comparative_matrix_consolidation -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |
| 09-02-01 | 02 | 2 | BENCH-02, BENCH-03 | T-09-02 | Dual-rank winner selector accurately separates Supervised Upper Bound from Unsupervised Operational Winner using F1 and PR-AUC tiebreakers | unit | `.\.venv\Scripts\python.exe -m pytest tests/test_generalization_synthesis.py -k test_dual_rank_winner_selection -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |
| 09-02-02 | 02 | 2 | BENCH-02 | T-09-02 | Multi-seed aggregator computes mean ± std across seeds [42, 123, 456] for winning approaches | unit | `.\.venv\Scripts\python.exe -m pytest tests/test_generalization_synthesis.py -k test_winning_method_multi_seed_aggregation -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |
| 09-03-01 | 03 | 3 | BENCH-03 | T-09-03 | Synthesis report generator outputs GENERALIZATION_SYNTHESIS_REPORT.md with domain shift failure modes and IoT negative transfer analysis | integration | `.\.venv\Scripts\python.exe -m pytest tests/test_generalization_synthesis.py -k test_synthesis_report_generation -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |
| 09-03-02 | 03 | 3 | BENCH-01, BENCH-02, BENCH-03 | T-09-03 | Automated runner script generates both JSON and Markdown artifacts in specified destination directory | integration | `.\.venv\Scripts\python.exe -m pytest tests/test_generalization_synthesis.py -k test_synthesis_runner_execution -v` | non-zero exit code or pytest failure | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `scripts/run_generalization_synthesis_benchmark.py` — synthesis benchmark runner supporting `--from-cache` and `--mock` modes
- [ ] `tests/test_generalization_synthesis.py` — unit and integration test suite covering BENCH-01, BENCH-02, and BENCH-03

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify and `<fails_when>`
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 5s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-11-06

