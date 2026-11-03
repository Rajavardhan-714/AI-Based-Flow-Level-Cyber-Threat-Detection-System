# AI-Based Flow-Level Cyber Threat Detection System

## Current State

**Milestone v1.0 shipped: 2026-11-03**

The system is complete and verified. All 4 phases executed; all 13 requirements satisfied.

- **In-distribution performance:** Fused F1 = 0.9935 (CIC-IDS2017 test set, α=0.0)
- **Augmentation winner:** SMOTE (only augmentor passing quality gate + DCR privacy check)
- **Explainability:** SHAP TreeExplainer + Streamlit dashboard operational
- **Evasion robustness:** F1 collapses at α ≥ 0.2 (centroid-directed perturbation)
- **Cross-dataset:** UNSW-NB15 zero-shot F1 = 0.0056 (domain shift confirmed — feature schema incompatibility)

## Next Milestone Goals

_Not yet planned. Candidates:_

- Adversarial training / feature regularization to improve evasion robustness beyond α=0.1
- Cross-dataset feature alignment pipeline for UNSW-NB15 (or other datasets)
- Live inference endpoint integrating the fusion model with streaming flow records
- Packaging and deployment (Docker, REST API, or integration with a SIEM)

## What This Is

A reproducible ML research and detection system for network intrusion detection on the CIC-IDS2017 dataset. It combines an unsupervised anomaly detector (Isolation Forest / UEBA) with a supervised XGBoost classifier, generates per-alert SHAP explanations, and evaluates whether synthetic data augmentation (CTGAN, TVAE, GaussianCopula, SMOTE) improves detection of rare and minority attack classes without introducing label leakage.

## Core Value

Accurate, low-latency, and explainable detection of rare network intrusion attack vectors through calibrated risk fusion and quality-gated synthetic data augmentation.

## Out of Scope (v1.0)

- Real-time kernel packet capture driver (system operates at the flow record level)
- Deep packet inspection / payload extraction (metadata and statistical flow features only)
- Fine-tuned cross-dataset transfer learning on UNSW-NB15

<details>
<summary>v1.0 Requirements (all satisfied — archived)</summary>

See [.planning/milestones/v1.0-REQUIREMENTS.md](.planning/milestones/v1.0-REQUIREMENTS.md) for full details.

### Data Pipeline & Splitting
- [x] DATA-01: Ingest 8 CIC-IDS2017 parquet files without metadata corruption
- [x] DATA-02: Enforce 70/15/15 stratified splits with zero record overlap
- [x] DATA-03: SHA-256 and row count audit logs in `data/processed/splits/audit.json`

### Modeling & Augmentation
- [x] MOD-01: UEBA Isolation Forest trained on benign baseline flows
- [x] MOD-02: XGBoost multi-class classifier with early stopping
- [x] MOD-03: Synthetic minority oversampling (CTGAN, TVAE, GaussianCopula, SMOTE)
- [x] MOD-04: Synthetic quality gate (discriminator AUC ≤ 0.95) and DCR privacy check
- [x] MOD-05: Weighted late-fusion risk scoring

### Explainability & Interface
- [x] UI-01: SHAP TreeExplainer per-alert attribution
- [x] UI-02: Streamlit dashboard (alert queues, risk distributions, SHAP waterfalls)

### Benchmarks & Evaluation
- [x] EVAL-01: 5-seed ablation — mean ± std for Precision, Recall, F1, PR-AUC
- [x] EVAL-02: Train-Synthetic-Test-Real (TSTR) evaluation for all generators
- [x] EVAL-03: Evasion robustness + cross-dataset generalization benchmarks

</details>
