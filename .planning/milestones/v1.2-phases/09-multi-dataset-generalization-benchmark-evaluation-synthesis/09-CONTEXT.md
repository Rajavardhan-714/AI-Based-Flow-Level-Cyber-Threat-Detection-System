# Phase 9 Context: Multi-Dataset Generalization Benchmark & Evaluation Synthesis

**Phase Goal:** Synthesize empirical results into a definitive multi-dataset generalization benchmark comparing all three paradigms (Semantic Feature Alignment Zero-Shot, Fine-Tuned Supervised Transfer, and Unsupervised Domain Adaptation) across all 4 target datasets, establishing the state of cross-dataset generalization for Milestone v1.1.

---

## Decisions

### D-01: Unified Multi-Approach Benchmark Matrix (BENCH-01)
- **Decision:** Consolidate evaluation records across all 3 cross-dataset strategies into a single canonical comparative matrix:
  1. **Phase 6 Aligned Zero-Shot:** Semantic feature alignment without target adaptation (`aligned_zeroshot_benchmark.json`).
  2. **Phase 7 Supervised Transfer:** Target-supervised retraining and warm-start booster continuation (`transfer_learning_benchmark.json`).
  3. **Phase 8 Unsupervised Domain Adaptation:** Statistical CORAL covariance alignment and adversarial PyTorch DANN (`domain_adaptation_benchmark.json`).
  4. **v1.0 Baseline:** Raw unaligned 11-feature baseline ($F_1 = 0.0056$).
- **Rationale:** Establishes direct apples-to-apples performance comparisons across identical held-out test splits, tracking F1, PR-AUC, ROC-AUC, Precision, and Recall.

### D-02: Statistical Multi-Seed Replication on Winning Methods (BENCH-02)
- **Decision:** Execute or aggregate multi-seed runs ($\ge 3$ seeds: `[42, 123, 456]`) for each target dataset's winning approach, reporting mean $\pm$ standard deviation.
- **Rationale:** Ensures conclusions are robust to random partition variance and hyperparameter initialization, fulfilling Nyquist scientific rigor.

### D-03: Domain Shift Diagnostics & Failure Mode Taxonomy (BENCH-03)
- **Decision:** Document an interpretable diagnosis for why specific adaptation strategies succeeded or degraded on each target environment:
  - **Campus LAN Networks (UNSW-NB15, CIC-IDS2018, NSL-KDD):** High transferability and strong alignment gains due to shared enterprise protocol distributions and high feature overlap.
  - **IoT / Embedded Networks (CICIOT2023):** Why supervised warm-starting experienced negative transfer ($\Delta F_1 = -1.0$) while unsupervised adversarial DANN representation learning restored generalization ($F_1 = 0.7944$).
- **Rationale:** Provides actionable guidance for network security practitioners deciding which model adaptation paradigm to employ based on target network telemetry characteristics.

### D-04: Automated Synthesis Runner & Report Generation
- **Decision:** Implement `scripts/run_generalization_synthesis_benchmark.py` that can either parse existing cached benchmark artifacts (`reports/benchmarks/*.json`) or execute live in `--mock` / full mode, generating:
  - `reports/benchmarks/cross_dataset_generalization_matrix.json`
  - `reports/benchmarks/cross_dataset_generalization_matrix.md`
  - `reports/benchmarks/GENERALIZATION_SYNTHESIS_REPORT.md`
- **Rationale:** Ensures fast, reproducible CI verification and definitive executive documentation for Milestone v1.1 completion.

---

## Scope Fences

- **In Scope:**
  - Synthesis benchmark script `scripts/run_generalization_synthesis_benchmark.py`.
  - Comprehensive comparison tables and artifacts in `reports/benchmarks/`.
  - In-depth qualitative and quantitative synthesis report `reports/benchmarks/GENERALIZATION_SYNTHESIS_REPORT.md`.
  - Integration test suite `tests/test_generalization_synthesis.py`.
  - Verification of BENCH-01, BENCH-02, and BENCH-03 requirements.

- **Out of Scope (Deferred to Milestone v1.2+):**
  - Live packet capture or streaming Zeek integration (STREAM-01).
  - Production Docker / REST API packaging (PKG-01).
  - Multi-class evasion attacks against domain-adapted models (ADV-01).

