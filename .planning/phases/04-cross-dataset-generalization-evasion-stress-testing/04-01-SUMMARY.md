---
phase: 04-cross-dataset-generalization-evasion-stress-testing
plan: 01
subsystem: evaluation
tags: [evasion, adversarial, robustness, perturbation, centroid-shift]
provides:
  - Adversarial centroid perturbation evaluation across alpha in {0.0, 0.1, 0.2, 0.5}
  - Detection rate, precision, recall, F1, and PR-AUC profiles for UEBA, XGBoost, and Fused models
  - evasion_robustness.json and evasion_results.csv artifacts
affects:
  - EVAL-03 requirement verification
actuals:
  tasks: 1
  commits: 1
tech-stack:
  added: []
  patterns: [adversarial-centroid-perturbation, late-fusion-stress-testing]
key-files:
  created:
    - evaluation_results/evasion_robustness.json
    - evaluation_results/evasion_results.csv
  modified:
    - src/evaluation/evasion_test.py
key-decisions:
  - "Evaluated perturbation shifts $X_{adv} = (1-\\alpha)X_{orig} + \\alpha \\mu_{benign}$ for $\\alpha \\in \\{0.0, 0.1, 0.2, 0.5\\}$."
  - "Recorded both fused and component model (UEBA, XGBoost) performance under perturbation."
duration: 4min
completed: 2026-11-03
status: complete
---

# Plan 04-01 Summary: Evasion Robustness Testing under Centroid Perturbation

**Model resilience against feature evasion evaluated across perturbation intensities $\alpha \in \{0.0, 0.1, 0.2, 0.5\}$.**

## Accomplishments
- Generated trained model checkpoints (`saved_models/ueba_model.joblib`, `saved_models/xgb_model.joblib`, `saved_models/fusion_model.pkl`) using seed 42.
- Evaluated adversarial feature shift toward benign centroid on test split for individual (UEBA, XGBoost) and Fused pipelines.
- Produced `evaluation_results/evasion_robustness.json` and `evaluation_results/evasion_results.csv`.
- Empirically observed performance degradation: Fused F1 remains 0.9935 at $\alpha=0.0$, drops to 0.0839 at $\alpha=0.1$, and 0.0 at $\alpha \ge 0.2$, while UEBA maintains residual anomaly sensitivity (PR-AUC 0.6224 at $\alpha=0.1$, 0.5192 at $\alpha=0.5$).

## Verification
- `evaluation_results/evasion_robustness.json` exists with valid metric records across all 4 perturbation levels.
- Evasion test script executed cleanly with exit code 0.

