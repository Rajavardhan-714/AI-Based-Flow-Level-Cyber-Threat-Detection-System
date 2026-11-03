# AI-Based Flow-Level Cyber Threat Detection System

## What This Is

A reproducible ML research and detection system for network intrusion detection on the CIC-IDS2017 dataset. It combines an unsupervised anomaly detector (Isolation Forest / UEBA) with a supervised XGBoost classifier, generates per-alert SHAP explanations, and evaluates whether synthetic data augmentation (CTGAN, TVAE, GaussianCopula, SMOTE) improves detection of rare and minority attack classes without introducing label leakage.

## Core Value

Accurate, low-latency, and explainable detection of rare network intrusion attack vectors through calibrated risk fusion and quality-gated synthetic data augmentation.

## Requirements

### Validated

- [x] Ingestion and cleaning of CIC-IDS2017 parquet datasets
- [x] Canonical 70/15/15 stratified train/val/test split generation (`audit.json`)
- [x] UEBA Isolation Forest baseline trained on benign network flows
- [x] Supervised XGBoost classifier tuned with validation early stopping
- [x] Synthetic data augmentors (CTGAN, TVAE, GaussianCopula, SMOTE)
- [x] Synthetic discriminator quality gate (AUC <= 0.95 threshold) and DCR privacy check
- [x] Weighted late-fusion risk scoring
- [x] SHAP TreeExplainer attribution and Streamlit interactive dashboard

### Active

- [ ] 5-seed statistical ablation benchmarking (`scripts/run_5seed_ablation_v2.py`)
- [ ] Complete cross-dataset transfer evaluation on UNSW-NB15
- [ ] Evasion robustness gradient stress testing (0%–50% perturbation toward benign centroid)

### Out of Scope

- Real-time kernel packet capture driver (system operates at the flow record level)
- Deep packet inspection / payload payload extraction (metadata and statistical flow features only)

