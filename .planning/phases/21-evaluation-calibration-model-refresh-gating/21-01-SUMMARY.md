---
phase: 21-evaluation-calibration-model-refresh-gating
plan: 01
subsystem: model-evaluation-gating
tags: [evaluation, evasion, latency, promotion-gate]
requires:
  - 20-captured-data-retraining-fine-tuning-pipeline
provides:
  - `PromotionTolerances`, `evaluate_candidate_dir`, `check_promotion_gate`
requirements:
  - GATE-01
  - GATE-02
status: complete
completed: "2026-12-08"
---

# Phase 21 Plan 01: Evaluation, Calibration & Model-Refresh Gating Summary

Implemented candidate evaluation (`evaluate_candidate_dir`) and regression-blocking promotion gating (`check_promotion_gate`) in `src/models/promotion_gate.py` (`GATE-01`, `GATE-02`).

## Verification
- `.\.venv\Scripts\python.exe -m pytest tests/test_promotion_gate.py tests/test_captured_retrainer.py tests/test_temporal_splitter.py tests/test_training_boundary.py -v -p no:cov`: **15 passed in 4.50s**
