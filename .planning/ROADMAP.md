# Roadmap: AI-Based Flow-Level Cyber Threat Detection System

## Overview

A structured roadmap taking the system from core dataset ingestion and hybrid model fusion to multi-seed ablation validation and cross-dataset testing.

## Phases

- [x] **Phase 1: Data Pipeline & Baseline Integrity** - Ingest CIC-IDS2017, generate verified stratified splits, and establish baseline classifiers.
- [x] **Phase 2: Hybrid Risk Fusion & Explainability** - Implement UEBA anomaly detection, XGBoost classifier, late fusion, and SHAP explainability dashboard.
- [x] **Phase 3: Multi-Seed Statistical Ablations & Augmentation Study** - Complete 5-seed benchmark runs across real vs augmented configurations and TSTR evaluations.
- [x] **Phase 4: Cross-Dataset Generalization & Evasion Stress-Testing** - Test transferability to UNSW-NB15 and measure resilience under centroid-directed evasion attacks.

## Phase Details

### Phase 1: Data Pipeline & Baseline Integrity
**Goal**: Establish clean, leak-free splits with verifiable audit trails.
**Requirements**: DATA-01, DATA-02, DATA-03
**Status**: Completed

### Phase 2: Hybrid Risk Fusion & Explainability
**Goal**: Combine unsupervised and supervised engines and expose interactive explanations.
**Requirements**: MOD-01, MOD-02, MOD-05, UI-01, UI-02
**Status**: Completed

### Phase 3: Multi-Seed Statistical Ablations & Augmentation Study
**Goal**: Rigorously benchmark whether synthetic augmentation measurably improves rare class recall without degrading precision.
**Requirements**: MOD-03, MOD-04, EVAL-01, EVAL-02
**Status**: Completed
**Plans**: 2 plans

Plans:
- [x] 03-01: 5-Seed Augmentation Ablation Benchmarking
- [x] 03-02: Synthetic Quality Gate Verification & Statistical Synthesis

### Phase 4: Cross-Dataset Generalization & Evasion Stress-Testing
**Goal**: Validate domain adaptation to UNSW-NB15 and resistance against adversarial feature evasion.
**Requirements**: EVAL-03
**Status**: Completed
**Plans**: 2 plans

Plans:
- [x] 04-01: Evasion Robustness Testing under Centroid Perturbation
- [x] 04-02: Cross-Dataset Generalization on UNSW-NB15

