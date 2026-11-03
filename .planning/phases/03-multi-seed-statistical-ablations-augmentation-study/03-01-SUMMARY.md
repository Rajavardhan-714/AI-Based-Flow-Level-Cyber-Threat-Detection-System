---
phase: 03-multi-seed-statistical-ablations-augmentation-study
plan: 01
subsystem: evaluation
tags: [ablation, statistical-testing, xgboost, random-forest, synthetic-data]
provides:
  - 5-seed benchmark results across C0, C1, C2, and C6 for RF and XGBoost
  - Seed 0 diagnostics for generative synthetic models (CTGAN, TVAE, GaussianCopula)
  - Verified evaluation metrics in ablation_5seed_v2_results.json
affects:
  - Phase 3 statistical synthesis and quality gate evaluation
actuals:
  tokens: 1500
  tasks: 1
  commits: 0
tech-stack:
  added: []
  patterns: [5-seed cross-validation, fixed-seed subsampling, class weight capping]
key-files:
  created: []
  modified:
    - reports/aug_checkpoints/ablation_5seed_v2_results.json
key-decisions:
  - Evaluated 12-class Macro F1 as headline metric excluding unlearnable single-instance rare classes.
  - Subsampled benign pool deterministically at 200,000 rows per seed to manage memory footprint while maintaining class balance.
duration: 1min
completed: 2026-11-03
status: complete
---

# Plan 03-01 Summary: 5-Seed Augmentation Ablation Benchmarking

**5-seed statistical ablation experiment verified across all baseline and synthetic augmentation conditions.**

## Accomplishments
- Verified full 5-seed completion for Random Forest and XGBoost under C0 (Real Unweighted), C1 (Real Capped Weights), C2 (SMOTE), and C6 (Random Oversampling).
- Confirmed seed 0 diagnostics recorded for deep generative models C3 (CTGAN), C4 (TVAE), and C5 (GaussianCopula).
- Validated per-seed outputs for 12-class Macro F1, Binary False Positive Rate, Web Attack Merged F1, and Bot F1.

## Files Verified
- `reports/aug_checkpoints/ablation_5seed_v2_results.json` — Structured JSON store with all per-seed metric payloads.

