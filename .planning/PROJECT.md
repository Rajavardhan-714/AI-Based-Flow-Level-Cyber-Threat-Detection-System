# AI-Based Flow-Level Cyber Threat Detection System

## Current Milestone

**v1.1: Cross-Dataset Generalization** — started 2026-11-04

Build and benchmark a dataset-agnostic generalization pipeline making the CIC-IDS2017-trained detection system work across multiple network capture environments. Three approaches will be compared: feature alignment preprocessing, fine-tuned transfer learning, and unsupervised domain adaptation. Target datasets: UNSW-NB15 (on disk), CIC-IDS2018, NSL-KDD, CICIOT2023.

**Zero-shot baseline (from v1.0):** UNSW-NB15 F1 = 0.0056 (11 mapped features; 57/77 CIC-IDS2017 features unmappable)

## Shipped: v1.0

**Milestone v1.0 shipped: 2026-11-03** — All 4 phases, all 13 requirements satisfied.

- **In-distribution performance:** Fused F1 = 0.9935 (CIC-IDS2017 test set, α=0.0)
- **Augmentation winner:** SMOTE (only augmentor passing quality gate + DCR privacy check)
- **Explainability:** SHAP TreeExplainer + Streamlit dashboard operational
- **Evasion robustness:** F1 collapses at α ≥ 0.2 (centroid-directed perturbation)
- **Cross-dataset zero-shot:** UNSW-NB15 F1 = 0.0056 (domain shift confirmed — feature schema incompatibility)

## What This Is

A reproducible ML research and detection system for network intrusion detection on the CIC-IDS2017 dataset. It combines an unsupervised anomaly detector (Isolation Forest / UEBA) with a supervised XGBoost classifier, generates per-alert SHAP explanations, and evaluates whether synthetic data augmentation (CTGAN, TVAE, GaussianCopula, SMOTE) improves detection of rare and minority attack classes without introducing label leakage.

## Core Value

Accurate, low-latency, and explainable detection of rare network intrusion attack vectors through calibrated risk fusion and quality-gated synthetic data augmentation.

## Out of Scope (v1.1)

- Adversarial training / evasion hardening (deferred to v1.2)
- Real-time / streaming inference endpoint
- Real-time kernel packet capture driver
- Deep packet inspection / payload extraction

## Out of Scope (v1.0 — permanent)

- Real-time kernel packet capture driver (system operates at the flow record level)
- Deep packet inspection / payload extraction (metadata and statistical flow features only)

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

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
