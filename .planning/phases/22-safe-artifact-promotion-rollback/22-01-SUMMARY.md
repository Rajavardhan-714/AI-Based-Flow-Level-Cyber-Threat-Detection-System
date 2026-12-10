---
phase: 22-safe-artifact-promotion-rollback
plan: 01
subsystem: model-artifact-promotion
tags: [atomic-swap, manifest, rollback, promotion]
requires:
  - 21-evaluation-calibration-model-refresh-gating
provides:
  - `PromotionError`, `promote_candidate`, `rollback_promotion`
requirements:
  - ROLL-01
  - ROLL-02
status: complete
completed: "2026-12-08"
---

# Phase 22 Plan 01: Safe Artifact Promotion & Rollback Summary

Implemented staged atomic model-artifact promotion (`promote_candidate`) with SHA-256 `active_manifest.json` and backup-based rollback (`rollback_promotion`) in `src/models/artifact_promoter.py`, completing Milestone v1.5 (`ROLL-01`, `ROLL-02`).

## Verification
- `.\.venv\Scripts\python.exe -m pytest tests/test_artifact_promoter.py -v -p no:cov`: **4 passed in 4.13s**
- `.\.venv\Scripts\python.exe -m pytest tests/ -q -p no:cov`: **323 passed, 2 skipped, 32 warnings in 71.95s**
