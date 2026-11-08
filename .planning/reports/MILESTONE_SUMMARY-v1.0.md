# Milestone v1.0 — Project Summary

**Generated:** 2026-11-04  
**Purpose:** Team onboarding and project review  
**Project:** AI-Based Flow-Level Cyber Threat Detection System  

---

## 1. Project Overview

**What This Is:**  
A reproducible ML research and detection system for network intrusion detection on the CIC-IDS2017 dataset. It combines an unsupervised anomaly detector (Isolation Forest / UEBA) with a supervised XGBoost multi-class classifier, generates per-alert SHAP explanations, and rigorously evaluates whether synthetic data augmentation (CTGAN, TVAE, GaussianCopula, SMOTE) improves detection of rare and minority attack classes — without introducing label leakage or privacy violations.

**Core Value:**  
Accurate, low-latency, and explainable detection of rare network intrusion attack vectors through calibrated risk fusion and quality-gated synthetic data augmentation.

**Target Users:**  
Security researchers and ML practitioners building intrusion detection systems who need reproducible benchmarks, interpretable model outputs, and honest evaluation of augmentation techniques.

**Milestone Status:**  
✅ **SHIPPED 2026-11-03** — All 4 phases complete, all 13 requirements satisfied.

**Headline Results:**
- In-distribution Fused F1 = **0.9935** (CIC-IDS2017 test set, no perturbation)
- Augmentation winner: **SMOTE** (sole augmentor passing quality gate + DCR privacy check)
- Evasion robustness: F1 collapses at **α ≥ 0.2** (adversarial sensitivity confirmed and documented)
- Cross-dataset zero-shot: UNSW-NB15 F1 = **0.0056** (domain shift confirmed; not a bug — expected given feature schema incompatibility)

**Out of Scope (v1.0):**
- Real-time kernel packet capture / deep packet inspection (system operates at the flow record level)
- Fine-tuned cross-dataset transfer learning on UNSW-NB15
- Online/streaming inference endpoint

---

## 2. Architecture & Technical Decisions

### Model Stack

- **Decision:** Unsupervised UEBA layer (Isolation Forest on benign-only flows)
  - **Why:** Provides anomaly signal for zero-day-like flows not represented in supervised training data; keeps the pipeline sensitive to novel attack patterns
  - **Phase:** Phase 2 (pre-GSD)

- **Decision:** Supervised XGBoost multi-class classifier with early stopping (`early_stopping_rounds=20`)
  - **Why:** Gradient-boosted trees handle tabular flow features well; early stopping on validation set prevents overfitting on CIC-IDS2017's imbalanced class distribution
  - **Phase:** Phase 2 (pre-GSD)

- **Decision:** Weighted late-fusion risk scoring (UEBA anomaly score + XGBoost class probability)
  - **Why:** Preserves the unsupervised signal even when supervised confidence is high; tunable weighting allows operator-specific sensitivity/precision tradeoff
  - **Phase:** Phase 2 (pre-GSD)

- **Decision:** SHAP TreeExplainer for per-alert attribution + Streamlit dashboard
  - **Why:** TreeExplainer is exact (not approximate) for XGBoost; Streamlit provides low-friction interactive exploration without a separate frontend build step
  - **Phase:** Phase 2 (pre-GSD)

### Data Strategy

- **Decision:** 70/15/15 stratified train/val/test splits by MetricGroup with SHA-256 + row-count audit log
  - **Why:** Prevents data leakage between splits; audit log makes splits reproducible and verifiable across machines
  - **Phase:** Phase 1 (pre-GSD)

- **Decision:** Whitespace-stripping in CIC-IDS2017 ingestion
  - **Why:** Column names in raw parquet files carry leading/trailing spaces causing silent key-not-found failures downstream
  - **Phase:** Phase 1 (pre-GSD)

### Augmentation Strategy

- **Decision:** SMOTE selected as the sole quality-passing augmentor (over CTGAN, TVAE, GaussianCopula)
  - **Why:** Deep generative models failed the held-out real-vs-synthetic discriminator AUC gate (AUC ≈ 0.999–1.000 vs threshold ≤ 0.95), indicating significant distribution shift. SMOTE achieved discriminator AUC 0.509–0.698 and low KS divergence (0.005–0.024), confirming it interpolates within the data manifold rather than memorizing it
  - **Phase:** Phase 3

- **Decision:** Discriminator AUC quality gate (≤ 0.95) + DCR privacy check as augmentation acceptance criteria
  - **Why:** A discriminator AUC near 1.0 means synthetic samples are trivially distinguishable from real ones — they won't generalize. DCR (Distance to Closest Real) prevents memorization / privacy leakage
  - **Phase:** Phase 3

### Evaluation Strategy

- **Decision:** 5-seed statistical ablation with mean ± std reporting (not single-run metrics)
  - **Why:** Single runs are insufficient to distinguish augmentation signal from random initialization noise; 5 seeds provide confidence intervals without excessive compute
  - **Phase:** Phase 3

- **Decision:** Centroid-directed adversarial perturbation $X_{adv} = (1-\alpha)X_{orig} + \alpha\mu_{benign}$ for evasion testing
  - **Why:** Represents the worst-case adversarial direction: the attacker shifts feature vectors toward the benign cluster centroid to evade detection; α parameterizes perturbation severity
  - **Phase:** Phase 4

- **Decision:** Zero-shot cross-dataset evaluation on UNSW-NB15 (no fine-tuning on target domain)
  - **Why:** Provides a clean lower bound on domain generalization without risking data leakage from UNSW-NB15 into the training procedure; reveals the true cost of feature schema mismatch
  - **Phase:** Phase 4

---

## 3. Phases Delivered

| Phase | Name | Status | One-Liner |
|-------|------|--------|-----------|
| 1 | Data Pipeline & Baseline Integrity | ✅ Complete | Ingested 8 CIC-IDS2017 parquets into 70/15/15 stratified, SHA-256-audited splits |
| 2 | Hybrid Risk Fusion & Explainability | ✅ Complete | UEBA + XGBoost late-fusion with SHAP explanations and Streamlit dashboard |
| 3 | Multi-Seed Statistical Ablations & Augmentation Study | ✅ Complete | 5-seed ablation confirms SMOTE as the only quality-passing augmentor; GAN variants rejected |
| 4 | Cross-Dataset Generalization & Evasion Stress-Testing | ✅ Complete | Evasion robustness profiled at α=0.0–0.5; zero-shot UNSW-NB15 transfer quantifies domain shift |

> **Note:** Phases 1 & 2 were pre-GSD work (no GSD phase directories). They are marked complete via `override_closeout`. Phases 3 & 4 have full GSD verification artifacts.

### Phase 3 Key Metrics — Augmentation Ablation (5-seed mean ± std, 12-class Macro F1)

| Augmentor | RF Macro-F1 | XGB Macro-F1 | Quality Gate |
|-----------|-------------|--------------|--------------|
| C0 — Real Unweighted | 0.8853 ± 0.0022 | 0.8886 ± 0.0081 | N/A (baseline) |
| C1 — Capped Weights | 0.8853 ± 0.0031 | 0.8859 ± 0.0028 | N/A |
| C2 — SMOTE | 0.8965 ± 0.0013 | 0.8809 ± 0.0023 | ✅ PASS (AUC 0.509–0.698) |
| C6 — Random Oversampling | 0.8999 ± 0.0006 | 0.8762 ± 0.0191 | N/A |
| C3 — CTGAN | — (seed 0 only) | — | ❌ FAIL (AUC ≈ 1.000) |
| C4 — TVAE | — (seed 0 only) | — | ❌ FAIL (AUC ≈ 1.000) |
| C5 — GaussianCopula | — (seed 0 only) | — | ❌ FAIL (AUC ≈ 0.999) |

### Phase 4 Key Metrics — Evasion & Cross-Dataset

| Scenario | Model | F1 | PR-AUC | Notes |
|----------|-------|----|--------|-------|
| α=0.0 (clean) | Fused | 0.9935 | — | Baseline in-distribution |
| α=0.1 | Fused | 0.0839 | — | Significant degradation |
| α=0.2 | Fused | 0.0 | — | Collapse |
| α=0.5 | Fused | 0.0 | — | Collapse |
| α=0.1 | UEBA | — | 0.6224 | Maintains residual anomaly signal |
| α=0.5 | UEBA | — | 0.5192 | Residual signal persists |
| CIC-IDS2017 D1 test | XGB (11 feats) | 0.9271 | 0.9683 | In-distribution mapped feature set |
| UNSW-NB15 zero-shot | XGB (11 feats) | 0.0056 | 0.5774 | Domain shift confirmed |

---

## 4. Requirements Coverage

### Data Pipeline & Splitting
- ✅ **DATA-01** — Ingest 8 CIC-IDS2017 parquets without metadata corruption  
  _Whitespace stripping applied in ingestion; all 8 files loaded cleanly into `data/processed/`_
- ✅ **DATA-02** — 70/15/15 stratified train/val/test splits by MetricGroup, zero record overlap  
  _Canonical splits verified via `data/processed/splits/audit.json`_
- ✅ **DATA-03** — SHA-256 and row count audit logs in `data/processed/splits/audit.json`  
  _Audit log present with hashes and row counts for all split files_

### Modeling & Augmentation
- ✅ **MOD-01** — UEBA Isolation Forest trained on benign baseline flows  
  _`src/models/ueba_model.py` — Isolation Forest on benign-only training rows; score fused at inference_
- ✅ **MOD-02** — XGBoost multi-class classifier with early stopping  
  _`src/models/supervised_model.py` — `early_stopping_rounds=20` on validation set_
- ✅ **MOD-03** — Synthetic minority oversampling (CTGAN, TVAE, GaussianCopula, SMOTE)  
  _All 4 augmentors implemented in `src/features/`; SMOTE passed quality gate; GAN variants rejected_
- ✅ **MOD-04** — Synthetic quality gate (discriminator AUC ≤ 0.95) and DCR privacy check  
  _Quality gate logic in augmentation pipeline; SMOTE: AUC 0.509–0.698, KS 0.005–0.024; GAN: AUC ≈ 1.000_
- ✅ **MOD-05** — Weighted late-fusion risk scoring  
  _`src/models/fusion_model.py` — weighted combination of UEBA anomaly score and XGBoost class probability_

### Explainability & Interface
- ✅ **UI-01** — Per-alert feature attribution using SHAP TreeExplainer  
  _SHAP TreeExplainer integrated; waterfall plots in `evaluation_results/`_
- ✅ **UI-02** — Streamlit dashboard with alert queues, risk distributions, and SHAP waterfalls  
  _Dashboard displays alert queue, risk score distribution, and per-alert SHAP waterfall_

### Benchmarks & Evaluation
- ✅ **EVAL-01** — 5-seed ablation with mean ± std for Precision, Recall, F1, PR-AUC  
  _`scripts/run_5seed_ablation_v2.py`; results in `evaluation_results/ablation_results_v2.json`_
- ✅ **EVAL-02** — Train-Synthetic-Test-Real (TSTR) evaluation for all generators  
  _SMOTE is the only augmentor passing both quality gate and TSTR fidelity check_
- ✅ **EVAL-03** — Evasion robustness benchmark (0–50% benign perturbation) + cross-dataset generalization  
  _Evasion: `evaluation_results/evasion_robustness.json`; Cross-dataset: `evaluation_results/cross_dataset_results.json`_

**13 / 13 requirements satisfied.**

---

## 5. Key Decisions Log

| ID | Decision | Phase | Rationale |
|----|----------|-------|-----------|
| D-01 | Late-fusion: UEBA anomaly score + XGBoost probability | Ph 2 | Preserves unsupervised signal for novel/zero-day-like flows |
| D-02 | 70/15/15 stratified splits locked by SHA-256 audit | Ph 1 | Reproducibility and leak prevention across machines |
| D-03 | SMOTE selected; GAN augmentors rejected | Ph 3 | CTGAN/TVAE/GaussianCopula failed discriminator AUC gate (≈1.000); SMOTE interpolates rather than memorizes |
| D-04 | Discriminator AUC ≤ 0.95 as quality gate | Ph 3 | Augmentor AUC near 1.0 → synthetic samples trivially distinguishable → won't generalize |
| D-05 | 5-seed ablation with mean ± std | Ph 3 | Single-run metrics conflate signal with initialization noise |
| D-06 | Centroid-directed perturbation for evasion ($\alpha$-parameterized) | Ph 4 | Worst-case adversarial direction toward benign cluster centroid |
| D-07 | Zero-shot cross-dataset transfer on UNSW-NB15 | Ph 4 | Clean generalization lower bound without target-domain leakage |
| D-08 | 11-feature aligned subset for cross-dataset evaluation | Ph 4 | Only overlapping semantic features between CIC-IDS2017 and UNSW-NB15 schemas |
| D-09 | Benign subsampling capped at 200,000 rows/seed | Ph 3 | Manages memory footprint while maintaining class balance for ablation |
| D-10 | Macro F1 on 12 classes as headline ablation metric | Ph 3 | Averages across all attack classes; excludes single-instance unlearnable classes |

---

## 6. Tech Debt & Deferred Items

### Known Weaknesses

| Item | Severity | Description |
|------|----------|-------------|
| Evasion collapse at α ≥ 0.1 | High | F1 drops from 0.9935 → 0.0839 at α=0.1 and to 0.0 at α≥0.2. Adversarial training, feature regularization, or ensemble diversity have not been applied |
| Cross-dataset domain shift | High | Zero-shot UNSW-NB15 F1 = 0.0056. 57 of 77 CIC-IDS2017 features (TCP flags, IAT stats, etc.) have no UNSW-NB15 equivalent. A feature alignment or domain adaptation pipeline is needed for multi-dataset deployment |
| Streamlit dashboard on static outputs | Medium | Dashboard is wired to pre-computed evaluation artefacts; it does not perform live inference. No REST/gRPC endpoint exists |
| GAN augmentors not fully 5-seeded | Low | CTGAN, TVAE, GaussianCopula were benchmarked only at seed 0 (failed quality gate immediately); full 5-seed runs were skipped intentionally |

### Deferred to Future Milestones

- **Adversarial training / feature regularization** — improve evasion robustness beyond α=0.1
- **Cross-dataset feature alignment pipeline** — domain adaptation or fine-tuning for UNSW-NB15 (or other datasets)
- **Live inference endpoint** — integrate fusion model with streaming flow records (Kafka, Zeek, etc.)
- **Real-time packet capture driver** — out of scope; system operates at flow-record level
- **Docker packaging / SIEM integration** — deployment artifact not yet produced

### Issues Resolved During Build

| Issue | Resolution |
|-------|-----------|
| CIC-IDS2017 column name inconsistencies | Whitespace stripping in ingestion pipeline |
| SMOTE imbalance on Web Attack subcategory | MetricGroup stratification applied |
| TSTR requires separate held-out real test set | No augmented samples in test split |
| Cross-dataset F1 ≈ 0 on saved models (77-feat XGBoost on 11-feat input) | Separate XGBoost retrained on 11-feature aligned subset; zero-shot result confirmed as domain shift not a bug |

---

## 7. Getting Started

### Prerequisites

```
Python 3.12 or 3.13
Windows 11 (or Linux — paths are relative)
```

### Setup

```powershell
# Install dependencies
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### Run Tests

```powershell
.venv\Scripts\python.exe -m pytest tests/ -v
# 19 tests should pass (13 split integrity + 6 cross-dataset)
```

### Run the Streamlit Dashboard

```powershell
.venv\Scripts\python.exe -m streamlit run app.py
```

### Run the 5-Seed Augmentation Ablation

```powershell
.venv\Scripts\python.exe scripts/run_5seed_ablation_v2.py
# Results: evaluation_results/ablation_results_v2.json
#          reports/aug_checkpoints/ablation_summary_table.csv
```

### Run Evasion Robustness Benchmark

```powershell
.venv\Scripts\python.exe -c "from src.evaluation.evasion_test import run_evasion; run_evasion()"
# Results: evaluation_results/evasion_robustness.json
#          evaluation_results/evasion_results.csv
```

### Run Cross-Dataset Generalization Evaluation

```powershell
.venv\Scripts\python.exe scripts/evaluate_cross_dataset.py
# Requires: Data Sets/UNSW-NB15/ parquet files on disk
# Results: evaluation_results/cross_dataset_unsw_results.json
#          evaluation_results/cross_dataset_unsw_results.csv
```

### Key Directories

| Path | Purpose |
|------|---------|
| `src/models/` | `SupervisedModel` (XGBoost), `UEBAModel` (Isolation Forest), `RiskFuser` |
| `src/features/` | Augmentors (SMOTE, CTGAN, TVAE, GaussianCopula), `cross_dataset_split.py` |
| `src/evaluation/` | `evasion_test.py` — adversarial perturbation pipeline |
| `saved_models/` | `xgb_model.joblib`, `ueba_model.joblib`, `fusion_model.pkl`, scalers |
| `data/processed/splits/` | Canonical train/val/test parquets + `audit.json` |
| `evaluation_results/` | All benchmark output JSONs and CSVs |
| `reports/aug_checkpoints/` | Ablation JSON checkpoints and summary CSV |
| `configs/` | `cross_dataset_mapping.yaml` — feature name mapping between datasets |
| `tests/` | `test_splits.py` (13 tests), `test_cross_dataset.py` (6 tests) |
| `.planning/` | GSD planning artifacts (ROADMAP, phases, milestones, reports) |

### Where to Look First

1. **`src/models/fusion_model.py`** — the core risk fusion logic
2. **`src/models/supervised_model.py`** — XGBoost training + inference
3. **`src/models/ueba_model.py`** — Isolation Forest anomaly detector
4. **`app.py`** — Streamlit dashboard entry point
5. **`scripts/run_5seed_ablation_v2.py`** — the full augmentation ablation pipeline
6. **`evaluation_results/`** — pre-computed results ready to inspect

---

## Stats

- **Timeline:** 2026-10-11 → 2026-11-03 (~23 days)
- **Phases:** 4 / 4 complete
- **Commits:** 7 (tagged at `v1.0`)
- **Files changed:** 70 (+20,921 / −51 lines from initial commit to v1.0)
- **Contributors:** rajavardhan.reddy@local.dev
- **Requirements satisfied:** 13 / 13
- **Tests passing:** 19 / 19

---

_Generated by `/gsd-milestone-summary` on 2026-11-04_  
_Milestone archived in `.planning/milestones/v1.0-ROADMAP.md` and `.planning/milestones/v1.0-REQUIREMENTS.md`_

