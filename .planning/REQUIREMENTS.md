# Requirements: AI-Based Flow-Level Cyber Threat Detection System

**Defined:** 2026-11-03
**Core Value:** Accurate, low-latency, and explainable detection of rare network intrusion attack vectors through calibrated risk fusion and quality-gated synthetic data augmentation.

## v1 Requirements

### Data Pipeline & Splitting
- [x] **DATA-01**: Ingest 8 CIC-IDS2017 parquet files without metadata corruption.
- [x] **DATA-02**: Enforce 70/15/15 train/val/test stratification on MetricGroup with zero record overlap across splits.
- [x] **DATA-03**: Verify SHA-256 and row count audit logs in `data/processed/splits/audit.json`.

### Modeling & Augmentation
- [x] **MOD-01**: Train unsupervised UEBA Isolation Forest on benign baseline flows.
- [x] **MOD-02**: Train supervised XGBoost multi-class classifier with early stopping.
- [x] **MOD-03**: Implement synthetic minority oversampling (CTGAN, TVAE, GaussianCopula, SMOTE).
- [x] **MOD-04**: Enforce synthetic quality gate (held-out real vs synth AUC <= 0.95) and DCR privacy check.
- [x] **MOD-05**: Implement weighted late-fusion risk score combining anomaly and threat probabilities.

### Explainability & Interface
- [x] **UI-01**: Generate per-alert feature attribution using SHAP TreeExplainer.
- [x] **UI-02**: Provide Streamlit dashboard displaying live alert queues, risk distributions, and SHAP waterfalls.

### Benchmarks & Evaluation
- [x] **EVAL-01**: Execute 5-seed statistical ablation reporting mean +/- std for Precision, Recall, F1, and PR-AUC.
- [x] **EVAL-02**: Execute Train-Synthetic-Test-Real (TSTR) evaluation for all generators.
- [x] **EVAL-03**: Execute evasion robustness benchmark under 0%–50% benign feature perturbation and cross-dataset generalization.

