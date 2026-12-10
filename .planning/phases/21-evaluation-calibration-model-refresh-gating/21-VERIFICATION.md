---
phase: 21-evaluation-calibration-model-refresh-gating
verified: "2026-12-08T10:49:00Z"
status: passed
score: 2/2 requirements verified
---

# Phase 21 Verification: Evaluation, Calibration & Model-Refresh Gating

**Status:** `passed`
**Score:** 2/2 requirements verified

| Requirement | Status | Evidence |
|---|---|---|
| GATE-01 | SATISFIED | `evaluate_candidate_dir` evaluates clean F1, centroid-directed evasion F1 ($\alpha=0.2$), and $p_{95}$ latency, writing `evaluation_report.json` (`test_gate01_evaluates_candidate_and_writes_report`). |
| GATE-02 | SATISFIED | `check_promotion_gate` passes non-regressing candidates and blocks clean F1, evasion F1, and latency regressions (`test_gate02_*`). |

## Test Results
- `tests/test_promotion_gate.py` + `tests/test_captured_retrainer.py` + `tests/test_temporal_splitter.py` + `tests/test_training_boundary.py`: **15 passed in 4.50s**
