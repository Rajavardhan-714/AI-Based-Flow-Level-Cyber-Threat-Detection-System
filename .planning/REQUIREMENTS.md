# Milestone v1.1 Requirements — Cross-Dataset Generalization

**Status:** COMPLETE — Milestone v1.1 Achieved ✅  
**Milestone:** v1.1  
**Core Value:** Build and benchmark a dataset-agnostic generalization pipeline making the CIC-IDS2017-trained detection system work across multiple network capture environments.

---

## Requirements

### Dataset Ingestion & Schema Mapping

- [x] **XDAT-01**: Implement dataset loaders for UNSW-NB15, CIC-IDS2018, NSL-KDD, and CICIOT2023 with consistent output schema (flow record → feature vector).
- [x] **XDAT-02**: Document per-dataset schema (feature names, dtypes, label encoding, known gaps) in `configs/dataset_schemas/`.

### Feature Alignment

- [x] **ALIGN-01**: Extend the common feature set beyond 11 features by engineering semantic equivalents for TCP flags, IAT statistics, and flow duration metrics where possible across all 4 target datasets.
- [x] **ALIGN-02**: Implement a `FeatureAligner` class that maps any supported dataset to the extended common feature space, with explicit handling of unmappable features (NaN or derived proxy).

### Fine-Tuned Transfer Learning

- [x] **XFER-01**: Retrain XGBoost on labeled data from each target dataset (using the extended aligned feature set) and evaluate on a held-out test split of that dataset.
- [x] **XFER-02**: Fine-tune the UEBA Isolation Forest on benign-only flows from each target dataset and evaluate anomaly score distributions.

### Unsupervised & Adversarial Domain Adaptation

- [x] **DA-01**: Implement statistical domain adaptation methods (CORAL covariance alignment and MMD) that align CIC-IDS2017 source features to each target dataset without using target labels.
- [x] **DA-02**: Implement adversarial domain adaptation (Domain-Adversarial Neural Network / DANN with gradient reversal layer) to learn domain-invariant representations across datasets.
- [x] **DA-03**: Evaluate zero-shot attack detection performance using domain-adapted features across target datasets, quantifying distribution divergence reduction and comparing directly against the raw baseline ($F_1 = 0.0056$).

### Benchmarked Comparison

- [x] **BENCH-01**: Produce a structured results table comparing all 3 approaches (feature alignment zero-shot, fine-tuned transfer, domain adaptation) across all 4 target datasets on F1 and PR-AUC.
- [x] **BENCH-02**: Run multi-seed experiments (≥ 3 seeds) for the best-performing approach per dataset and report mean ± std.
- [x] **BENCH-03**: Identify and document the winning approach per dataset with an interpretable explanation of why it works (or doesn't).

---

## Future Requirements (Deferred to v1.2+)

- **ADV-01**: Adversarial training / feature regularization to improve evasion robustness beyond α=0.1.
- **STREAM-01**: Real-time streaming inference endpoint connecting fusion model to network interfaces (Kafka, Zeek, etc.).
- **PKG-01**: Production containerization (Docker, REST API, SIEM integration).

## Out of Scope (v1.1)

- Adversarial training / evasion hardening (deferred to v1.2)
- Real-time packet capture / DPI (operates strictly at flow metadata level)
- Cloud-hosted auto-scaling infrastructure

---

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| XDAT-01 | Phase 5 | Complete |
| XDAT-02 | Phase 5 | Complete |
| ALIGN-01 | Phase 6 | Complete |
| ALIGN-02 | Phase 6 | Complete |
| XFER-01 | Phase 7 | Complete |
| XFER-02 | Phase 7 | Complete |
| DA-01 | Phase 8 | Complete |
| DA-02 | Phase 8 | Complete |
| DA-03 | Phase 8 | Complete |
| BENCH-01 | Phase 9 | Complete |
| BENCH-02 | Phase 9 | Complete |
| BENCH-03 | Phase 9 | Complete |

