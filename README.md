# AI-Based Flow-Level Cyber Threat Detection System
## Using Synthetic Data Augmentation and Behavioral Analysis

A reproducible ML research pipeline for network intrusion detection on the
**CIC-IDS2017** dataset.  The system fuses an **unsupervised anomaly detector**
(Isolation Forest / UEBA) with a **supervised XGBoost classifier**, produces
per-alert **SHAP explanations**, and evaluates whether **synthetic data
augmentation** (CTGAN, TVAE, GaussianCopula, SMOTE) improves detection of
rare attack classes.

> **What "prediction" means here.** Sentinel assigns each scored network flow a
> **per-flow threat probability**, which the service and dashboard convert into a
> risk tier and alerts. It does **not** forecast future attacks, attacker intent,
> or attack timing; it scores traffic that has already been observed.

---

## Key Capabilities

| Capability | Implementation |
|---|---|
| **Data Ingestion** | Loads 8 CIC-IDS2017 no-metadata parquet files, cleans corrupted labels, drops duplicates |
| **Stratified Split** | 70/15/15 train/val/test with stratification on MetricGroup |
| **Generalization Tests** | Leave-one-attack-out (Bot) + UNSW-NB15 cross-dataset (stubbed) |
| **Synthetic Augmentation** | CTGAN, TVAE, GaussianCopula, SMOTE on mid-sized minorities; honest evaluation on Rare class |
| **Synth Quality Gate** | Real-vs-synthetic detector (disjoint A/B halves); gate: held-out AUC ≤ 0.95 |
| **Unsupervised UEBA** | Isolation Forest trained on benign-only baseline |
| **Supervised Classifier** | XGBoost with early stopping, tuned on validation set |
| **Risk Fusion** | Weighted late-fusion, weights grid-searched on validation only |
| **Explainability** | SHAP TreeExplainer for per-alert feature attribution |
| **Evaluation** | 5-seed mean ± std; Precision, Recall, F1, PR-AUC, FPR, per-class recall |
| **Ablations** | Real-only vs Augmented; UEBA-only vs Supervised-only vs Fused |
| **TSTR** | Train-Synthetic-Test-Real for each augmentation method |
| **Evasion Robustness** | Feature perturbation toward benign centroid (0–50%) |
| **Privacy Check** | Distance-to-Closest-Record (DCR) near-copy leakage test |
| **Dashboard** | Streamlit app with risk trends, alert table, SHAP bar charts |

---

## Project Summary

For a plain-language walkthrough of the full system — how a raw flow travels
from the dataset through training, the FastAPI engine, and the React dashboard,
plus a page-by-page guide to Monitor / Alerts / Alert Detail / Health / Connect —
see **[`docs/PROJECT_SUMMARY.md`](docs/PROJECT_SUMMARY.md)**.

---

## Dataset Integrity

Canonical splits used in all experiments (hashes in `data/processed/splits/audit.json`):

| Split | Rows |
|---|---:|
| `data/processed/splits/train.parquet` | 1,561,828 |
| `data/processed/splits/val.parquet`   |   334,678 |
| `data/processed/splits/test.parquet`  |   334,678 |

Row counts verified by `src/data_generation/audit_and_split.py`.

---

## Project Structure

```
├── configs/
│   └── data_config.yaml               # All paths, splits, class lists
├── src/
│   ├── data_generation/
│   │   ├── audit_and_split.py         # Deterministic split + audit
│   │   ├── load_real_data.py          # Ingest & clean CIC-IDS2017 parquets
│   │   └── synthetic_augmentor.py     # CTGAN / TVAE / SMOTE augmentation
│   ├── features/
│   │   └── split.py                   # Stratified + LOOCV splits, StandardScaler
│   ├── models/
│   │   ├── ueba_model.py              # Isolation Forest wrapper
│   │   ├── supervised_model.py        # XGBoost wrapper
│   │   ├── fusion_model.py            # Weighted late fusion
│   │   └── train.py                   # 5-seed training orchestrator
│   ├── evaluation/
│   │   ├── metrics.py                 # Core metric functions
│   │   ├── tstr_eval.py               # Train-Synthetic-Test-Real
│   │   ├── ablation.py                # With/without synthetic & model ablations
│   │   ├── evasion_test.py            # Robustness under feature perturbation
│   │   └── quality_checks.py          # DCR near-copy leakage check
│   ├── explain/
│   │   └── shap_explainer.py          # SHAP TreeExplainer wrapper
│   └── dashboard/
│       └── app.py                     # Streamlit threat-detection dashboard
├── scripts/
│   ├── synth_quality_eval.py          # Fresh synth generation + quality gate
│   └── run_augmentation_ablation.py   # 5-seed downstream ablation
├── data/
│   ├── processed/splits/              # Canonical parquets + audit.json
│   └── synthetic/                     # Raw synth parquets + global_scaler.joblib
├── evaluation_results/                # CSVs, JSONs from evaluations
├── saved_models/                      # Best model checkpoints
└── requirements.txt
```

---

## Quick Start

```bash
# 1. Install
pip install -r requirements.txt

# 2. Set data path (or edit configs/data_config.yaml)
export CIC_IDS_DATA_PATH="/path/to/CIC-IDS2017-parquets"

# 3. Deterministic split + audit
python -m src.data_generation.audit_and_split

# 4. Synthetic quality evaluation and gate check
python scripts/synth_quality_eval.py

# 5. Train & evaluate (5 seeds)
python -m src.models.train

# 6. Ablations & TSTR
python -m src.evaluation.ablation
python -m src.evaluation.tstr_eval

# 7. Evasion robustness
python -m src.evaluation.evasion_test

# 8. Privacy / leakage check
python -m src.evaluation.quality_checks

# 9. Dashboard
streamlit run src/dashboard/app.py
```

---

## Metrics Reported

All results are **mean ± std over 5 random seeds**.

| Metric | Scope |
|---|---|
| Precision, Recall, F1 | Binary (attack vs benign) |
| PR-AUC | Probability-ranked |
| FPR (False Positive Rate) | Critical for SOC triage |
| Per-class Recall | Including grouped "Rare" (Heartbleed + Sql Injection + Infiltration) |

---

## Feature Sets

| Feature Set | Description |
|---|---|
| **Feature Set A** (Full 77-D, D1) | All 77 flow-level features from CIC-IDS2017. Strong detection across all attack types. |
| **Feature Set B** (Cross-Dataset 11) | 11 generic features computable from CIC-IDS2017 and UNSW-NB15. **Limitation: Feature Set B is nearly blind to web attacks** (XSS, Brute Force, Infiltration). Detection rates for these classes are low because the 11 generic features do not capture the HTTP-layer signals that distinguish them from benign traffic. Results for these classes under Feature Set B are a cross-dataset generalization lower bound, not a classifier failure. |

---

## Limitations

1. **No temporal or entity features.**  CIC-IDS2017 no-metadata files lack
   timestamps, IPs, and port columns.  All detection is **flow-level**
   (single-flow classification).  This prevents UEBA per-user baselines,
   time-windowed sequence models, and early-warning / lead-time analysis.

2. **Random-split scores are optimistic.**  Similar flows from the same attack
   session leak across train/test.  The LOOCV and cross-dataset tests give a
   more realistic (lower) estimate of generalization.

3. **Rare class is too small for generative models.**  With only ~49 total
   training samples (Heartbleed 8, Web Attack - Sql Injection 15, Infiltration
   26), CTGAN/TVAE will either memorize or produce noise.  Results for these
   classes are reported as case studies without a PASS/FAIL gate because val
   set sizes of 1–5 make the held-out detector AUC unreliable.

4. **Random Forest class weighting comparability.** The discrepancy between
   first-run numbers and subsequent runs is explained for Feature Set A;
   Feature Set B remains open (unweighted yields 2,581 FPs and weighted
   yields 4,919 FPs, whereas old F1 0.9296 / recall 0.9329 implies ~3,700 FPs).
   XGBoost binary and XGBoost 15-class macro-F1 reproduced consistently.

5. **Single dataset.**  Results may not transfer to other network environments.
   The UNSW-NB15 cross-dataset test (stubbed) would provide evidence of
   transferability.

---

## Configuration

All paths are resolved via `configs/data_config.yaml`.  The CIC-IDS2017 path
can be overridden with **`CIC_IDS_DATA_PATH`**.  No personal paths are
hardcoded in source code.

### Service runtime

The FastAPI service (`src/service/app.py`) is configured through environment
variables:

| Variable | Default | Purpose |
|---|---|---|
| `CORS_ALLOW_ORIGINS` | local Vite origins | Comma-separated exact dashboard origins. A literal `*` disables credentials. |
| `MAX_WS_FRAME_BYTES` | `1048576` | Maximum accepted WebSocket frame size (1 MiB). |
| `MAX_STREAM_BATCH` | `1000` | Maximum flows scored per `/stream` frame. |
| `MODEL_DIR` | `saved_models` | Directory containing pre-trained artifacts. |
| `BATCH_SIZE` | `50` | Streaming micro-batch size. |
| `FUSION_METHOD` | `soft_or` | Risk-fusion strategy. |

`docker compose up --build` applies these defaults and runs the container as a
non-root user with a read-only root filesystem, dropped Linux capabilities, and
CPU/memory limits.

The runtime image installs only `requirements-service.txt` (FastAPI, uvicorn,
NumPy/pandas/scikit-learn/XGBoost). The research stack in `requirements.txt`
(`torch`, `sdv`/`ctgan`, `streamlit`, `shap`, plotting libraries) is not shipped
to production. Shared synthetic-data generators live in `src/data/synthetic.py`;
`tests/fixtures/synthetic_datasets.py` re-exports them for backward
compatibility.

---

## License

Research / academic use.
