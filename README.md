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

For the exhaustive reference — repository layout, data contracts, every endpoint,
capture-store schema, frontend services, model artifacts, milestone history,
configuration, and quality gates — see
**[`docs/PROJECT_DETAILS.md`](docs/PROJECT_DETAILS.md)**.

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

## Limitations & Resolution Status

1. **No temporal or entity features — *Solved for streaming & capture; dataset constraint on static CIC-IDS2017 parquets*.**
   - *Solved in streaming & capture:* Streaming PCAP/Zeek/Suricata ingestion (`FlowAggregator`, v1.2), SQLite WAL capture (`src/service/capture/store.py`, v1.4), and metadata-preserving external loaders (`src/data/metadata_dataset_loader.py` for UNSW-NB15, CIC-IDS2017 `TrafficLabelling`, and NetFlow v2 CSVs) record `server_ts`/`timestamp`, `src_ip`, `dst_ip`, `src_port`, `dst_port`, and `flow_id`. Bidirectional endpoint-pair alert correlation (`canonicalFlowPair`, v1.6) merges responder flows into the same incident, and `src/models/temporal_entity_analyzer.py` (`load_flow_events_from_capture_db`, `analyze_captured_entities`, `EntityBaselineTracker`, `compute_windowed_sequence_features`, `analyze_lead_time`) runs per-entity UEBA baselines, rolling-window sequence features, and early-warning lead-time analysis directly on SQLite-captured, streaming, and metadata-bearing datasets.
   - *Dataset constraint:* The static `CIC-IDS2017` no-metadata parquet files themselves omit timestamps, IPs, and port columns on disk, so offline single-dataset CIC-IDS2017 evaluation remains single-flow classification.

2. **Random-split scores are optimistic — *Solved for captured retraining (v1.5)*.**
   - *Remaining:* The static CIC-IDS2017 research split (`audit_and_split.py`) is 70/15/15 stratified, evaluated alongside LOOCV and cross-dataset tests.
   - *Solved in retraining pipeline:* `split_captured_temporal` (`src/retrain/split.py`, v1.5) enforces chronological ordering and `src_ip`/group-aware train/val/test partitioning with automated leakage gates before retraining (`retrain_from_captured_csv`).

3. **Rare class is too small for generative models — *Solved (bounded interpolation & CV gating)*.**
   - *Previous constraint:* With ~49 total training samples (Heartbleed 8, Web Attack - Sql Injection 15, Infiltration 26), CTGAN/TVAE memorize or emit noise, and single-split validation sizes of 1–5 make held-out AUC unreliable.
   - *Solution:* `src/data_generation/rare_class_handler.py` (wired into `synthetic_augmentor.py`) enforces `MIN_GENERATIVE_SAMPLES = 100`, routing ultra-rare classes away from CTGAN/TVAE to bounded convex interpolation (`generate_rare_interpolations`) with non-duplication checks, and evaluates them via stratified K-fold cross-validation + DCR privacy gating (`evaluate_rare_class_cv`).

4. **Random Forest class weighting comparability — *Solved (tempered weighting & threshold calibration)*.**
   - *Previous discrepancy:* On Feature Set B, unweighted RF yielded 2,581 FPs and uncapped inverse-frequency RF yielded 4,919 FPs (vs. intermediate ~3,700 FPs).
   - *Solution:* `src/models/rf_weight_calibration.py` parameterizes power-tempered class weights (`compute_tempered_rf_weights`, $\gamma \in [0, 1]$ with optional benign-relative cap), provides FPR-targeted threshold calibration (`calibrate_rf_binary_threshold`), and compares unweighted, tempered ($\gamma = 0.5$), capped-balanced, and uncapped-balanced variants deterministically (`reconcile_rf_weighting_variants`).

5. **Single dataset (UNSW-NB15 cross-dataset test stubbed) — *Solved (v1.1)*.**
   Multi-dataset ingestion (`UNSW-NB15`, `CSE-CIC-IDS2018`, `NSL-KDD`, `CIC-IoT-2023`), 4-tier semantic feature alignment (`FeatureAligner`), target transfer learning, and unsupervised/adversarial domain adaptation (CORAL/MMD and PyTorch DANN) are implemented and benchmarked in `src/models/` and `src/evaluation/`.

### Dashboard & Streaming Limitations (Solved in v1.6)

- **Live WebSocket `/stream` push telemetry:** `src/service/stream_broadcaster.py` and `WebSocket /stream?mode=push` emit periodic heartbeats, `correlation_id` values, and autonomous scored-flow pushes consumed by `frontend/src/services/streamClient.ts` with reconnect/backoff and polling fallback.
- **Bidirectional alert correlation:** `frontend/src/services/alertCorrelation.ts` normalizes bidirectional endpoint pairs (`canonicalFlowPair`) so responder flows merge into the same incident.
- **Operator authentication & label auditing:** `src/service/auth.py` enforces constant-time `X-Operator-Token` / Bearer verification when `OPERATOR_API_TOKENS` or `OPERATOR_API_TOKEN` is configured, persisting `operator_id` on `labels` across `/capture/labels`, `/capture/stats`, and `/capture/export.csv`.
- **Live collector & containment actions:** `src/service/action_routes.py` provides `/actions/collector`, `/actions/collector/test`, `/actions/collector/rotate-secret`, and `/actions/block-source`, wired into `Connect` and `AlertDetail` when connected outside Demo Mode.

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
| `OPERATOR_API_TOKENS` | *(unset)* | Optional comma-separated `token:operator_id` pairs enabling `X-Operator-Token` / Bearer auth on `/capture/*` and `/actions/*`. |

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
