---
last_mapped_commit: d7ba0543e3215dc3aa23552dc4d522b56c388099
last_mapped_at: 2026-11-03
---
# Known Concerns & Technical Debt

**Analysis Date:** 2026-11-03

## Computational & Resource Constraints

- **Multi-Million Row Ingestion:** The full CIC-IDS2017 dataset comprises ~2.8M flow records. In-memory processing requires sufficient RAM (>= 16GB) during Parquet loading and XGBoost training.
- **Deep Generative Model Training Time:** CTGAN and TVAE models require considerable GPU/CPU compute to converge compared to classical sampling techniques (SMOTE / RandomOverSampler).

## Class Imbalance & Evaluation Realism

- **Rare Attack Classes:** Extreme minority attacks (e.g. Heartbleed, Infiltration, SQL Injection) have very low support in the dataset. Synthetic augmentation on extreme minorities risks overfitting or generating unrealistic artifacts, requiring honest evaluation on held-out test splits.

## Cross-Dataset Generalization

- **Feature Alignment:** Adapting network flow models trained on CIC-IDS2017 to UNSW-NB15 requires mapping disparate column representations and header definitions. Stubbed implementations require finalized mapping functions.

## Large Artifacts & Git Hygiene

- Parquet datasets and `.joblib` model dumps must remain excluded from Git tracking via `.gitignore`.
