# AI-Based Flow-Level Cyber Threat Detection System

## Current Milestone

**v1.2: Evasion Hardening & Production Pipeline** — started 2026-11-07

Transition the hybrid threat detection engine from research prototypes into an evasion-robust, real-time streaming, and containerized production detection pipeline.

### Core Objectives (v1.2)
1. **Adversarial Training & Robust Regularization (ADV-01):** Defend the hybrid detection engine (UEBA + XGBoost/DANN fusion) against centroid-directed evasion attacks, ensuring $F_1 \ge 0.85$ at perturbation intensity $\alpha = 0.2$ without degrading clean-data $F_1$ by more than $0.02$.
2. **Real-Time Streaming Flow Inference (STREAM-01):** Ingest and analyze live network telemetry via PCAP replay and Zeek/Suricata flow logs, achieving a $p_{95}$ per-flow inference latency under $50\text{ ms}$.
3. **Production Containerization & SIEM Packaging (PKG-01):** Provide a production Dockerfile and docker-compose deployment serving a FastAPI service (`POST /predict`, `GET /health`, `WebSocket /stream`) with validated alert emission in both CEF and JSON formats.

---

## Shipped Milestones

### ✅ v1.1: Cross-Dataset Generalization (Shipped: 2026-11-07)

- **Target Datasets Ingested:** UNSW-NB15, CSE-CIC-IDS2018, NSL-KDD, CIC-IoT-2023.
- **Feature Alignment:** 4-tier semantic alignment (`FeatureAligner`) mapping up to 73 features (100% coverage on CIC-IDS2018).
- **Zero-Shot Aligned Generalization:** $F_1 \ge 0.9496$ on enterprise campus LANs (vs $F_1 = 0.0056$ raw v1.0 baseline).
- **Transfer Learning Discovery:** Uncovered the **Inductive Bias Trap** on CICIOT2023 ($\Delta F_1 = -1.0$) under XGBoost warm-start continuation due to gradient dead zones on IoT telemetry.
- **Unsupervised Domain Adaptation:** Closed-form CORAL reduced covariance distance by ~70% and MMD by ~95%. PyTorch DANN with Gradient Reversal Layer achieved $F_1 = 0.9915$ on NSL-KDD (exceeding supervised retraining) and recovered $F_1 = 0.7944$ on CICIOT2023 without target labels.
- **Synthesis Benchmark:** Consolidated 7 paradigms into automated evaluation matrices and published `GENERALIZATION_SYNTHESIS_REPORT.md`.

### ✅ v1.0: AI-Based Threat Detection System (Shipped: 2026-11-03)

- **In-distribution performance:** Fused F1 = 0.9935 (CIC-IDS2017 test set, α=0.0)
- **Augmentation winner:** SMOTE (only augmentor passing quality gate + DCR privacy check)
- **Explainability:** SHAP TreeExplainer + Streamlit dashboard operational
- **Evasion robustness:** F1 collapses at α ≥ 0.2 (centroid-directed perturbation)
- **Cross-dataset zero-shot:** UNSW-NB15 F1 = 0.0056 (domain shift confirmed — feature schema incompatibility)

---

## What This Is

A reproducible ML research and detection system for network intrusion detection across heterogeneous capture environments. It combines an unsupervised anomaly detector (Isolation Forest / UEBA) with a supervised XGBoost classifier, generates per-alert SHAP explanations, utilizes quality-gated synthetic augmentation (SMOTE), and deploys statistical (CORAL) and adversarial (DANN) domain adaptation to generalize across enterprise LAN and IoT networks without target domain labels. In v1.2, it introduces adversarial evasion hardening, PCAP/Zeek streaming inference, and SIEM-ready microservice packaging.

## Core Value

Accurate, low-latency, and explainable detection of rare network intrusion attack vectors through calibrated risk fusion, quality-gated synthetic data augmentation, domain-invariant unsupervised representation learning, and evasion-hardened streaming telemetry inference.

## Out of Scope (v1.2)

- Hardware FPGA/ASIC acceleration
- Deep packet inspection / payload extraction (metadata and statistical flow features only)
- Real-time kernel packet capture driver (operates strictly at flow record/PCAP level)

---

<details>
<summary>v1.1 Requirements (all 12 satisfied — archived)</summary>

- `XDAT-01`: Multi-dataset ingestion loaders with standardized 5-column schema
- `XDAT-02`: Per-dataset schema configurations & documentation in `configs/dataset_schemas/`
- `ALIGN-01`: Common feature set expanded beyond 11 raw features
- `ALIGN-02`: Reusable `FeatureAligner` class for deterministic feature mapping
- `XFER-01`: Supervised XGBoost target retraining & continuation
- `XFER-02`: Benign-only UEBA Isolation Forest adaptation
- `DA-01`: Statistical domain adaptation (CORAL & MMD) without target labels
- `DA-02`: Adversarial domain adaptation with PyTorch DANN
- `DA-03`: Zero-shot attack detection benchmark vs raw baseline ($F_1 = 0.0056$)
- `BENCH-01`: Structured results table comparing 3 approaches across 4 datasets
- `BENCH-02`: Multi-seed experiments (≥ 3 seeds) reporting mean ± std
- `BENCH-03`: Winning approach per dataset documented with interpretable domain shift explanation

See: [`.planning/milestones/v1.1-REQUIREMENTS.md`](milestones/v1.1-REQUIREMENTS.md)

</details>

<details>
<summary>v1.0 Requirements (all 13 satisfied — archived)</summary>

- `DATA-01`: Ingest 8 CIC-IDS2017 parquet files
- `DATA-02`: Enforce 70/15/15 train/val/test stratification on MetricGroup
- `DATA-03`: Verify SHA-256 and row count audit logs in `data/processed/splits/audit.json`
- `MOD-01`: Train unsupervised UEBA Isolation Forest on benign baseline flows
- `MOD-02`: Train supervised XGBoost multi-class classifier with early stopping
- `MOD-03`: Implement synthetic minority oversampling (CTGAN, TVAE, GaussianCopula, SMOTE)
- `MOD-04`: Enforce synthetic quality gate (AUC <= 0.95) and DCR privacy check
- `MOD-05`: Implement weighted late-fusion risk score combining anomaly and threat probabilities
- `UI-01`: Generate per-alert feature attribution using SHAP TreeExplainer
- `UI-02`: Provide Streamlit dashboard displaying live alert queues and waterfalls
- `EVAL-01`: Execute 5-seed statistical ablation reporting mean ± std
- `EVAL-02`: Execute Train-Synthetic-Test-Real (TSTR) evaluation
- `EVAL-03`: Execute evasion robustness benchmark under benign feature perturbation

See: [`.planning/milestones/v1.0-REQUIREMENTS.md`](milestones/v1.0-REQUIREMENTS.md)

</details>
