---
phase: 19-time-flow-aware-splitting-leakage-gates
plan: 01
subsystem: data-splitting
tags: [temporal-split, group-split, leakage-gate, captured-export]
requires:
  - 18-training-boundary-proof-gates
provides:
  - `SplitLeakageError`, `validate_split_leakage`, `split_captured_temporal`
requirements:
  - SPLIT-01
  - SPLIT-02
status: complete
completed: "2026-12-08"
---

# Phase 19 Plan 01: Time/Flow-Aware Splitting & Leakage Gates Summary

Implemented deterministic temporal and group-aware train/val/test splitting (`split_captured_temporal`) and automated leakage/class-presence gates (`validate_split_leakage`) in `src/data/temporal_splitter.py` (`SPLIT-01`, `SPLIT-02`).

## Verification
- `.\.venv\Scripts\python.exe -m pytest tests/test_temporal_splitter.py tests/test_training_boundary.py -v -p no:cov`: **9 passed in 2.13s**
