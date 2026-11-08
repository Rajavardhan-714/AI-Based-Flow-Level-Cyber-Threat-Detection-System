---
phase: "10"
slug: "adversarial-evasion-hardening"
status: draft
nyquist_compliant: true
wave_0_complete: false
created: "2026-11-08"
---

# Phase 10 — Validation Strategy: Adversarial Evasion Hardening & Robust Regularization

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|---|---|
| **Framework** | pytest 8.2.2 |
| **Config file** | default pytest discovery / pyproject.toml |
| **Quick run command** | `.\.venv\Scripts\pytest tests/test_adversarial_generator.py -q` |
| **Full suite command** | `.\.venv\Scripts\pytest tests/test_adversarial_generator.py tests/test_adversarial_trainer.py tests/test_evasion_hardening.py -q` |
| **Estimated runtime** | ~15 seconds |

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Target Metric | Test Type | Automated Command | Status |
|---|---|:---:|---|---|---|---|:---:|
| 10-01-01 | 01 | 1 | ADV-01, ADV-04 | Centroid computation & perturbation generator | unit | `pytest tests/test_adversarial_generator.py -k test_centroid_perturbation` | ⬜ pending |
| 10-01-02 | 01 | 1 | ADV-01, ADV-04 | Blended training dataset creation | unit | `pytest tests/test_adversarial_generator.py -k test_blend_adversarial_dataset` | ⬜ pending |
| 10-02-01 | 02 | 2 | ADV-01, ADV-02 | Adversarially regularized XGBoost training | unit | `pytest tests/test_adversarial_trainer.py -k test_adversarial_training` | ⬜ pending |
| 10-02-02 | 02 | 2 | ADV-01, ADV-02 | Robust risk fusion & recalibration | unit | `pytest tests/test_adversarial_trainer.py -k test_robust_risk_fuser` | ⬜ pending |
| 10-03-01 | 03 | 3 | ADV-02, ADV-03 | Robustness benchmark: $F_1 \ge 0.85$ at $\alpha = 0.2$ | integration | `pytest tests/test_evasion_hardening.py -k test_evasion_robustness_target` | ⬜ pending |
| 10-03-02 | 03 | 3 | ADV-03, ADV-04 | Clean performance floor: drop $\le 0.02$ at $\alpha = 0.0$ | integration | `pytest tests/test_evasion_hardening.py -k test_clean_performance_floor` | ⬜ pending |
| 10-03-03 | 03 | 3 | ADV-04 | No modification to `FeatureAligner` or v1.1 transfer code | audit | `pytest tests/test_evasion_hardening.py -k test_v11_codebase_integrity` | ⬜ pending |

