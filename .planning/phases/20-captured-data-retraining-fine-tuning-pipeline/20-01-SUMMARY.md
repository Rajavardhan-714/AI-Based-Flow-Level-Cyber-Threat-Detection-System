---
phase: 20-captured-data-retraining-fine-tuning-pipeline
plan: 01
subsystem: model-retraining
tags: [xgboost, ueba, calibration, provenance, captured-retrainer]
requires:
  - 19-time-flow-aware-splitting-leakage-gates
provides:
  - `RetrainConfig`, `calibrate_thresholds_on_val`, `retrain_from_captured_csv`
requirements:
  - RETRAIN-01
  - RETRAIN-02
status: complete
completed: "2026-12-08"
---

# Phase 20 Plan 01: Captured-Data Retraining & Fine-Tuning Pipeline Summary

Implemented reproducible captured-data retraining (`retrain_from_captured_csv`) and val-only threshold calibration (`calibrate_thresholds_on_val`) in `src/models/captured_retrainer.py`, emitting staged joblib artifacts, `threshold_calibration.json`, and `retrain_manifest.json` (`RETRAIN-01`, `RETRAIN-02`).

## Verification
- `.\.venv\Scripts\python.exe -m pytest tests/test_captured_retrainer.py tests/test_temporal_splitter.py tests/test_training_boundary.py -v -p no:cov`: **12 passed in 3.77s**
