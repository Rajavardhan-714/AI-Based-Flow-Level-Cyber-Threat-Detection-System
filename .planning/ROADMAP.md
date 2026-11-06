# Roadmap: AI-Based Flow-Level Cyber Threat Detection System

## Milestones

- ✅ **[v1.0 — Shipped 2026-11-03](.planning/milestones/v1.0-ROADMAP.md)** — Data pipeline, hybrid fusion, SHAP explainability, multi-seed ablation, evasion & cross-dataset evaluation (Phases 1–4, all complete)
- ✅ **[v1.1 — Shipped 2026-11-06](.planning/ROADMAP.md)** — Cross-dataset generalization: multi-dataset ingestion, semantic feature alignment, transfer learning, unsupervised domain adaptation, and comparative benchmarking (Phases 5–9, all complete)
- 📋 **v1.2 Evasion Hardening & Production Pipeline** — Adversarial training, streaming flow inference, SIEM integration (Phases 10+, planned)

## Phases

<details>
<summary>✅ v1.0 AI-Based Threat Detection System (Phases 1–4) — SHIPPED 2026-11-03</summary>

- [x] **Phase 1: Ingestion & Splitting** — Ingest 8 CIC-IDS2017 parquet files with 70/15/15 stratified split and audit logs
- [x] **Phase 2: Hybrid Detection Engine** — UEBA Isolation Forest, XGBoost classifier, synthetic augmentation, and SHAP explainability
- [x] **Phase 3: Multi-Seed Statistical Ablations & Augmentation Study** — 5-seed statistical ablation across baseline and synthetic augmentations
- [x] **Phase 4: Cross-Dataset Generalization & Evasion Stress-Testing** — Evasion robustness curve and UNSW-NB15 zero-shot baseline evaluation

</details>

### ✅ v1.1 Cross-Dataset Generalization (Completed 2026-11-06)

- [x] **Phase 5: Multi-Dataset Ingestion & Schema Standardization** — Ingest UNSW-NB15, CIC-IDS2018, NSL-KDD, and CICIOT2023 with unified flow record schema and documentation
- [x] **Phase 6: Semantic Feature Alignment Engine** — Expand common feature set with semantic equivalents and implement flexible `FeatureAligner`
- [x] **Phase 7: Fine-Tuned Target Transfer Learning** — Retrain XGBoost and fine-tune UEBA Isolation Forest on target dataset distributions
- [x] **Phase 8: Unsupervised & Adversarial Domain Adaptation** — Align CIC-IDS2017 source distributions to target domains via CORAL/MMD and DANN (gradient reversal) without target labels
- [x] **Phase 9: Multi-Dataset Generalization Benchmark & Evaluation Synthesis** — Cross-dataset comparative benchmark table, multi-seed runs, and synthesis analysis

## Phase Details

### Phase 5: Multi-Dataset Ingestion & Schema Standardization
**Goal**: Ingest network flow data from UNSW-NB15, CIC-IDS2018, NSL-KDD, and CICIOT2023 with verified schema standardization and documentation.
**Depends on**: Phase 4
**Requirements**: XDAT-01, XDAT-02
**Success Criteria** (what must be TRUE):
  1. Data loaders for UNSW-NB15, CIC-IDS2018, NSL-KDD, and CICIOT2023 reliably parse raw files into standard DataFrames without schema errors or corrupted types.
  2. Each dataset loader emits a unified flow record interface with normalized column typings, binary/multi-class label encodings, and verified benign/attack split counts.
  3. Per-dataset schema configurations and data dictionaries exist in `configs/dataset_schemas/` detailing exact feature sets, dtypes, label mappings, and known feature gaps.
  4. An automated audit script or smoke test runs across all 4 loaders verifying row counts, missing values, and column integrity against schema specifications.
**Plans**: 3 plans (all complete)

Plans:
- [x] 05-01-PLAN.md — Declarative Dataset Schemas & Synthetic Test Fixtures
- [x] 05-02-PLAN.md — Unified Dataset Loaders & Memory-Efficient Streaming Ingestion
- [x] 05-03-PLAN.md — Automated Acquisition Scripts & Reproducible Split Audits

### Phase 6: Semantic Feature Alignment Engine
**Goal**: Establish a unified semantic feature space bridging CIC-IDS2017 features to target datasets with automated mapping and proxy derivation.
**Depends on**: Phase 5
**Requirements**: ALIGN-01, ALIGN-02
**Success Criteria** (what must be TRUE):
  1. The common feature set expands beyond the 11 raw overlapping features to include engineered semantic equivalents for TCP flags, IAT statistics, and flow duration across supported datasets.
  2. A reusable `FeatureAligner` class maps any ingested flow dataset into the expanded shared feature space with deterministic column ordering.
  3. Unmappable features are explicitly handled with documented strategies (imputation or domain-derived proxy calculations) without pipeline failures.
  4. Zero-shot baseline evaluation using the expanded aligned feature set is executable and verified, providing updated zero-shot baseline metrics.
**Plans**: 3 plans (all complete)

Plans:
- [x] 06-01-PLAN.md — Semantic Feature Taxonomy & Declarative Alignment Specifications
- [x] 06-02-PLAN.md — Reusable FeatureAligner Engine & Domain Proxy Derivation
- [x] 06-03-PLAN.md — Zero-Shot Cross-Dataset Benchmark & Baseline Comparison

### Phase 7: Fine-Tuned Target Transfer Learning
**Goal**: Measure transferability and adaptation limits when supervised and unsupervised models are retrained or fine-tuned directly on target network flows.
**Depends on**: Phase 6
**Requirements**: XFER-01, XFER-02
**Success Criteria** (what must be TRUE):
  1. Supervised XGBoost models train successfully on target dataset train splits (aligned feature set) and evaluate on held-out test splits, outputting classification metrics (Precision, Recall, F1, PR-AUC).
  2. UEBA Isolation Forest anomaly detectors fine-tune exclusively on benign target network flows for each target dataset.
  3. Benign vs. malicious anomaly score distributions are generated and verified for each target environment, confirming separation quality.
  4. Calibrated risk fusion models combine target-fine-tuned XGBoost and Isolation Forest scores to establish supervised upper-bound transfer benchmarks.
**Plans**: 3 plans (all complete)

Plans:
- [x] 07-01-PLAN.md — Supervised Target Retraining & Warm-Start Booster Continuation
- [x] 07-02-PLAN.md — Benign-Only UEBA Behavioral Anomaly Adaptation & Quantile Re-Calibration
- [x] 07-03-PLAN.md — Multi-Seed Transfer Benchmark, Negative Transfer Analysis & Reporting

### Phase 8: Unsupervised & Adversarial Domain Adaptation
**Goal**: Adapt CIC-IDS2017 source models to unlabeled target network domains using statistical distribution alignment (CORAL/MMD) and adversarial domain adaptation (DANN).
**Depends on**: Phase 6
**Requirements**: DA-01, DA-02, DA-03
**Success Criteria** (what must be TRUE):
  1. Statistical domain adaptation algorithms (CORAL covariance alignment and MMD Maximum Mean Discrepancy) are implemented to align source and target feature distributions without target labels.
  2. A Domain-Adversarial Neural Network (DANN) architecture with a Gradient Reversal Layer (GRL) is implemented to train a domain-invariant feature extractor.
  3. Source CIC-IDS2017 representations are transformed to align with each target dataset's distribution in the common feature space.
  4. Domain-adapted classifiers achieve zero-shot attack detection on target datasets with measurable improvement over the raw unadapted baseline ($F_1 > 0.0056$).
  5. Feature distribution discrepancy before and after alignment is quantified using statistical divergence metrics (e.g., Frobenious norm of covariance difference or MMD distance).
**Plans**: 3 plans (all complete)

Plans:
- [x] 08-01-PLAN.md — Statistical Domain Adaptation with Analytical CORAL & Multi-Scale MMD
- [x] 08-02-PLAN.md — Adversarial Domain Adaptation with PyTorch DANN & Gradient Reversal Layer
- [x] 08-03-PLAN.md — Multi-Seed Domain Adaptation Benchmark, Divergence Reduction & Reporting

### Phase 9: Multi-Dataset Generalization Benchmark & Evaluation Synthesis
**Goal**: Synthesize empirical results into a multi-dataset generalization benchmark across alignment, transfer, and adaptation approaches.
**Depends on**: Phase 7, Phase 8
**Requirements**: BENCH-01, BENCH-02, BENCH-03
**Success Criteria** (what must be TRUE):
  1. A comprehensive benchmark table compares zero-shot aligned transfer, fine-tuned supervised transfer, and unsupervised domain adaptation across all 4 datasets on F1, Precision, Recall, and PR-AUC.
  2. Multi-seed experiments (≥ 3 seeds) execute for the winning method on each dataset, reporting mean ± standard deviation for all core evaluation metrics.
  3. An evaluation synthesis report documents domain shift bottlenecks, why specific adaptation strategies succeeded or failed per dataset, and actionable architectural recommendations.
  4. An automated benchmark test or runner reproduces the complete comparative evaluation table from cached models or artifacts.
**Plans**: 3 plans

Plans:
- [x] 09-01-PLAN.md — Benchmark Cache Ingestion & Cross-Approach Consolidation Matrix (BENCH-01)
- [x] 09-02-PLAN.md — Dual-Rank Winner Selection & Multi-Seed Statistical Aggregation (BENCH-02, BENCH-03)
- [x] 09-03-PLAN.md — Domain Shift Diagnostics, Report Synthesis & Automated Runner CLI (BENCH-01, BENCH-02, BENCH-03)

## Progress

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. Ingestion & Splitting | v1.0 | 0/0 | Complete | 2026-11-03 |
| 2. Hybrid Detection Engine | v1.0 | 0/0 | Complete | 2026-11-03 |
| 3. Multi-Seed Statistical Ablations | v1.0 | 2/2 | Complete | 2026-11-03 |
| 4. Cross-Dataset & Evasion Stress-Testing | v1.0 | 2/2 | Complete | 2026-11-03 |
| 5. Multi-Dataset Ingestion & Schema Standardization | v1.1 | 3/3 | Complete | 2026-11-04 |
| 6. Semantic Feature Alignment Engine | v1.1 | 3/3 | Complete | 2026-11-05 |
| 7. Fine-Tuned Target Transfer Learning | v1.1 | 3/3 | Complete | 2026-11-06 |
| 8. Unsupervised Domain Adaptation | v1.1 | 3/3 | Complete | 2026-11-06 |
| 9. Multi-Dataset Benchmark & Synthesis | v1.1 | 3/3 | Complete | 2026-11-06 |
