# Phase 10 Context: Adversarial Evasion Hardening & Robust Regularization

## Locked Decisions & Guidelines (User Directives)
- **Primary Goal (ADV-01, ADV-02, ADV-03):** Harden the hybrid threat detection engine (UEBA + XGBoost/DANN fusion) against centroid-directed feature perturbation evasion attacks.
- **Robustness Target (ADV-02):** Fused model $F_1 \ge 0.85$ at perturbation intensity $\alpha = 0.2$ on test data (improving over the v1.0 baseline of $F_1 = 0.0000$).
- **Clean Performance Floor (ADV-03):** Clean-data ($\alpha = 0.0$) test $F_1$ drop must not exceed $0.02$ compared to unperturbed baseline ($F_1 \ge 0.9735$).
- **Codebase Integrity (ADV-04):** Do NOT change `FeatureAligner` or prior v1.1 transfer-learning code except where strictly required for adversarial hardening inference.
- **Benchmark Reuse:** Reuse `src/evaluation/evasion_test.py` methodology to measure before-and-after performance consistently.
- **Working Rules:** Surface assumptions explicitly before planning; keep changes surgical with no refactors beyond the task; every requirement needs a verifiable pass/fail check.

