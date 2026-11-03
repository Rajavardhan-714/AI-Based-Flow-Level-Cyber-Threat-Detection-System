---
last_mapped_commit: d7ba0543e3215dc3aa23552dc4d522b56c388099
last_mapped_at: 2026-11-03
---
# External Integrations & Data Sources

**Analysis Date:** 2026-11-03

## Datasets

**CIC-IDS2017:**
- Format: Parquet files without metadata headers
- Scope: 8 daily capture files containing benign traffic and attack scenarios (DoS, DDoS, PortScan, Bot, Brute Force, Web Attacks, Infiltration)
- Base Path: Configured via `configs/data_config.yaml` (`cic_ids_path` or `CIC_IDS_DATA_PATH` env var)
- Split Outputs: `data/processed/splits/{train,val,test}.parquet` with integrity audit `data/processed/splits/audit.json`

**UNSW-NB15:**
- Format: CSV / Parquet
- Scope: Cross-dataset generalization evaluation
- Location: `data/raw/UNSW-NB15`

## Storage & Artifacts

**Model Checkpoints:**
- Stored in `saved_models/` (`.joblib` format)
- Includes trained IsolationForest baselines, XGBoost classifiers, and late-fusion calibrated weights

**Evaluation & Metrics:**
- Outputs stored in `evaluation_results/` and `reports/aug_checkpoints/` (JSON, CSV, figures)

## UI & Serving

**Streamlit Dashboard:**
- Local web interface running on port 8501 (`streamlit run src/dashboard/app.py`)
- Reads split parquets and models directly from disk without external database dependencies
