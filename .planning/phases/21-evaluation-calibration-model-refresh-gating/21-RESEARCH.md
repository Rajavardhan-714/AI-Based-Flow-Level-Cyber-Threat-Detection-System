# Phase 21 Research: Evaluation, Calibration & Model-Refresh Gating

**Phase:** 21 — Evaluation, Calibration & Model-Refresh Gating (milestone v1.5)
**Requirements:** GATE-01, GATE-02
**Researched:** 2026-12-08

---

## Findings

1. **Candidate Artifacts (`src/models/captured_retrainer.py`):** `retrain_from_captured_csv()` emits `supervised_xgb.joblib`, `ueba_isoforest.joblib`, `scaler.joblib`, `threshold_calibration.json`, and `retrain_manifest.json`.
2. **Evaluation Metrics (`GATE-01`):** Evaluate on held-out `test_df` for `clean_f1`, centroid-directed evasion F1 at $\alpha = 0.2$, and `p95_latency_ms` per flow, emitting `evaluation_report.json`.
3. **Regression Gate (`GATE-02`):** Compare candidate vs. baseline metrics against `PromotionTolerances` (`max_clean_f1_drop`, `max_evasion_f1_drop`, `max_p95_latency_ms`, `min_clean_f1`) and return `{"passed": bool, "reasons": [...]}` before Phase 22 promotion.
