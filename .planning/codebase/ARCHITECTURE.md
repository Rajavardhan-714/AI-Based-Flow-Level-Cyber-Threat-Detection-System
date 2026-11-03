---
last_mapped_commit: d7ba0543e3215dc3aa23552dc4d522b56c388099
last_mapped_at: 2026-11-03
---
# Architecture

**Analysis Date:** 2026-11-03

## Pattern Overview

**Overall Architecture:** Modular ML Research & Production Pipeline (ETL -> Synthetic Augmentation -> Risk Fusion Classifier -> SHAP Explainability -> Interactive Dashboard).

**Key Characteristics:**
- **Decoupled Data & Modeling Layers:** Data loading, splitting, and augmentation operate independently of model training logic.
- **Dual-Engine Threat Detection (Late Fusion):** Combines unsupervised anomaly detection (UEBA / Isolation Forest) with supervised classification (XGBoost).
- **Quality Gates:** Synthetic samples must pass a real-vs-synthetic discriminator test (held-out AUC <= 0.95) and privacy checks (Distance-to-Closest-Record) before augmenting training data.
- **Reproducible Evaluation Protocol:** Fixed random seeds with 5-seed mean +/- std across Precision, Recall, F1, PR-AUC, and FPR.

## Architectural Layers

1. **Ingestion & Feature Processing (`src/data_generation/`, `src/features/`):**
   - Handles corrupted label cleansing, duplicate removal, time-window aggregations, and stratified train/val/test splits.
2. **Synthetic Augmentation (`src/data_generation/synthetic_augmentor.py`):**
   - Supports CTGAN, TVAE, GaussianCopula, and SMOTE for mid-sized minority attack classes while preserving honest evaluation on rare classes.
3. **Model Inference & Fusion (`src/models/`):**
   - `ueba_model.py`: Isolation Forest trained purely on benign baseline traffic.
   - `supervised_model.py`: Multi-class XGBoost classifier tuned with validation early stopping.
   - `fusion_model.py`: Calibrated weighted late fusion of unsupervised anomaly score and supervised threat probabilities.
4. **Explainability (`src/explain/`):**
   - `shap_explainer.py`: Fast TreeExplainer providing local and global feature attribution for flagged security alerts.
5. **Evaluation Suite (`src/evaluation/`):**
   - Metrics calculation, Train-Synthetic-Test-Real (TSTR) evaluation, evasion perturbation testing, and ablation studies.
6. **Presentation (`src/dashboard/`):**
   - Streamlit dashboard providing alert feeds, risk score distributions, and interactive SHAP waterfalls.

## Data Flow

```text
Raw CIC-IDS2017 Parquet Files
             │
             ▼
   [audit_and_split.py] ──> data/processed/splits/{train,val,test}.parquet
             │
             ├──────────────────────────┐
             ▼                          ▼
  [UEBA: Isolation Forest]     [Synthetic Augmentor]
  (Trained on Benign only)       (CTGAN / TVAE / SMOTE)
             │                          │
             │                          ▼
             │                 [Augmented Train Split]
             │                          │
             │                          ▼
             │                 [Supervised XGBoost]
             │                          │
             └──────────┬───────────────┘
                        ▼
               [Risk Late Fusion]
                        │
                        ▼
               [SHAP TreeExplainer]
                        │
                        ▼
            [Streamlit UI / Reports]
```
