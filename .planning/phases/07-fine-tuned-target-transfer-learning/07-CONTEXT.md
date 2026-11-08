# Phase 7 Context: Fine-Tuned Target Transfer Learning

**Phase Goal:** Measure transferability and adaptation limits when supervised (XGBoost) and unsupervised (UEBA Isolation Forest) models are retrained or fine-tuned directly on target network flows using the Phase 6 aligned feature space.

---

## Decisions

### D-01: Two-Pronged Supervised Transfer Protocol (Full Retrain vs Warm-Start)
- **Decision:** Evaluate two supervised transfer paradigms for each target dataset:
  1. **Full Target Retraining:** Train a fresh XGBoost estimator on target domain train splits using Phase 6 aligned features.
  2. **Warm-Start Booster Adaptation:** Continue training the pre-trained CIC-IDS2017 XGBoost model via XGBoost's `xgb_model` booster continuation mechanism with reduced learning rate ($\eta = 0.05$) to preserve source knowledge while adapting tree leaf weights.
- **Rationale:** Comparing warm-start against fresh retraining reveals whether source-domain inductive bias helps or hinders target convergence (detecting positive vs negative transfer).

### D-02: Target Sample-Efficiency Profiling (10%, 25%, 50%, 100%)
- **Decision:** Measure detection performance across varying target supervision budgets ($N \in \{10\%, 25\%, 50\%, 100\%\}$ of available target training data).
- **Rationale:** Network defense teams rarely have millions of labeled target flows. Quantifying sample efficiency identifies how many target labels are required to surpass zero-shot performance.

### D-03: Benign-Only UEBA Anomaly Re-Calibration (XFER-02)
- **Decision:** Fit the UEBA Isolation Forest strictly on benign flows (`label_binary == 0`) from target domain training splits.
- **Rationale:** Unsupervised behavioral anomaly detection must adapt to target network normal baselines (e.g., IoT device chatter vs enterprise workstations) without learning from attack contamination.

### D-04: Negative Transfer Quantification
- **Decision:** Explicitly compute and report the Transfer Delta ($\Delta F_1 = F_{1,\text{warm-start}} - F_{1,\text{retrained}}$ and $\Delta F_1 = F_{1,\text{transfer}} - F_{1,\text{zeroshot}}$).
- **Rationale:** Identifies domain boundaries where source knowledge degrades target performance (e.g. IoT perimeter flows vs campus LAN).

### D-05: Multi-Seed Statistical Replication ($\ge 3$ seeds)
- **Decision:** Run all transfer training experiments over $\ge 3$ random seeds (42, 123, 456) and report mean $\pm$ standard deviation for all primary metrics (F1, PR-AUC, ROC-AUC).

### D-06: Checkpoint Serialization & Benchmark Reporting
- **Decision:** Save adapted target model artifacts under `saved_models/transfer/<dataset>/` and output structured benchmark records to `reports/benchmarks/transfer_learning_benchmark.json` and `.md`.

---

## Scope Fences

- **In Scope:**
  - Supervised transfer trainer (`src/models/transfer_trainer.py`) supporting full retrain, warm-start fine-tuning, and sample efficiency curves.
  - Unsupervised UEBA adapter (`src/models/ueba_adapter.py`) fitting domain-specific benign baselines.
  - Multi-seed benchmark runner (`scripts/run_transfer_benchmark.py`).
  - Unit and integration tests in `tests/test_transfer_trainer.py`, `tests/test_ueba_adapter.py`, and `tests/test_transfer_benchmark.py`.

- **Out of Scope (Deferred to Phase 8+):**
  - Unsupervised/adversarial domain adaptation without target labels (CORAL, MMD, DANN — Phase 8).
  - Final cross-approach multi-milestone synthesis (Phase 9).
  - Streaming inference / live capture endpoints (Milestone v1.2).

