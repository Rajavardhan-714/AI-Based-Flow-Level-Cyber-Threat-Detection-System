# Phase 6 Context: Semantic Feature Alignment Engine

**Phase Goal:** Establish a unified semantic feature space bridging CIC-IDS2017 features to target datasets with automated mapping, proxy derivation, and zero-shot baseline benchmarking.

---

## Decisions

### D-01: Reference Target Feature Ontology
- **Decision:** Align all target datasets toward CIC-IDS2017's 77-feature flow space.
- **Rationale:** The hybrid detection model (UEBA Isolation Forest + Optuna-tuned XGBoost + Isotonic Calibrated Fusion) trained in Milestone v1.0 expects CIC-IDS2017 feature signatures. Aligning to this source space enables direct zero-shot cross-dataset evaluation without altering the pre-trained model weights, creating an authentic benchmark for feature-level generalization.

### D-02: Four-Tier Feature Alignment Hierarchy
- **Decision:** Categorize all feature mappings into 4 explicit tiers:
  1. **Tier 1 (Direct):** Exact physical identity (e.g., source packets, destination packets, destination port).
  2. **Tier 2 (Derived Mathematical):** Deterministic mathematical transformation (e.g., duration in seconds to microseconds `dur * 1e6`, packet rate `(spkts + dpkts) / dur`, byte rate, packet length mean).
  3. **Tier 3 (Domain-Derived Proxy):** Semantic inference of underlying protocol behavior (e.g., inferring TCP SYN, FIN, RST, ACK flags from UNSW-NB15 `state` values and `synack`/`ackdat` latencies; inferring flags from NSL-KDD `flag` codes).
  4. **Tier 4 (Unmappable / Imputed):** Features with no physical or semantic counterpart (e.g., active/idle subflow timers when only aggregate flow records exist). Handled via explicit NaN or reference median imputation, tracked via a companion boolean `alignment_mask`.

### D-03: Declarative YAML Alignment Contracts
- **Decision:** Store per-dataset alignment rules in `configs/feature_alignments/<dataset>.yaml`.
- **Rationale:** Decouples raw ingestion schemas (`configs/dataset_schemas/`) from cross-dataset semantic transformation rules. Each mapping specifies `target_feature`, `tier`, `source_inputs`, `formula` or `proxy_rule`, and `description`.

### D-04: Non-Destructive Metadata Passthrough
- **Decision:** `FeatureAligner.align()` outputs a DataFrame containing all target aligned feature columns while strictly passing through the 5 standard metadata columns established in Phase 5: `label_raw`, `label_binary`, `label_multiclass`, `protocol_standard`, and `source_dataset`.

### D-05: Alignment Coverage Audit & Missingness Metrics
- **Decision:** Compute and log the `alignment_coverage_ratio` (percentage of non-imputed features) for every dataset. Target coverage:
  - CIC-IDS2018: $\ge 90\%$ (shared CICFlowMeter ancestry)
  - CICIOT2023: $\ge 45\%$ (IoT perimeter features + explicit TCP flags)
  - UNSW-NB15: $\ge 35\%$ (expanded from $\sim 14\%$ in v1.0's 11-feature overlap)
  - NSL-KDD: $\ge 25\%$ (connection-level metrics to flow-level proxies)

### D-06: Zero-Shot Evaluation Benchmark Protocol
- **Decision:** Run zero-shot evaluation using the trained v1.0 hybrid model on held-out test splits of all 4 aligned target datasets, recording PR-AUC, ROC-AUC, F1-score, Precision, and Recall. Directly compare against the raw 11-feature baseline ($F_1 = 0.0056$ on UNSW-NB15).

---

## Scope Fences

- **In Scope:**
  - Semantic feature mapping and proxy derivation for TCP flags, IAT, duration, byte/packet rates, packet lengths, and window sizes.
  - Reusable, deterministic `FeatureAligner` class in `src/features/feature_aligner.py`.
  - Declarative configuration files in `configs/feature_alignments/`.
  - Zero-shot evaluation runner in `scripts/evaluate_aligned_zeroshot.py`.
  - Unit and integration tests in `tests/test_feature_aligner.py` and `tests/test_feature_alignment_schemas.py`.

- **Out of Scope (Deferred to Phase 7+):**
  - Supervised retraining or fine-tuning on target labels (Phase 7: Transfer Learning).
  - Unsupervised feature distribution alignment via CORAL, MMD, or DANN (Phase 8: Domain Adaptation).
  - Hyperparameter re-tuning for target datasets.

