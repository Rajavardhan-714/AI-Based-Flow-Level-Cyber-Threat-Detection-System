# Phase 20 Research: Captured-Data Retraining & Fine-Tuning Pipeline

**Phase:** 20 — Captured-Data Retraining & Fine-Tuning Pipeline (milestone v1.5)
**Requirements:** RETRAIN-01, RETRAIN-02
**Researched:** 2026-12-08

---

## Findings

1. **Models & Scaler:** `SupervisedModel` (`src/models/supervised_model.py`), `UEBAModel` (`src/models/ueba_model.py`), and `RiskFuser` (`src/models/fusion_model.py`) all accept `np.ndarray` / `pd.DataFrame` with 77 canonical `CIC_IDS2017_ORDERED_FEATURES`.
2. **Leakage-Free Pipeline:** `load_captured_export_csv` -> `split_captured_temporal` -> `StandardScaler.fit_transform(X_train)` -> `SupervisedModel.fit` + `UEBAModel.fit(X_train_benign)` -> `calibrate_thresholds_on_val(y_val, fused_val)`.
3. **Provenance (`RETRAIN-02`):** `compute_model_id` (`src/service/capture/model_id.py`) + SHA-256 of the input CSV + `random_state` seed recorded in `retrain_manifest.json` alongside `threshold_calibration.json`.
4. **Boundary Integrity:** `src/features/feature_aligner.py` remains untouched; retraining writes only to its staged `output_dir`.
