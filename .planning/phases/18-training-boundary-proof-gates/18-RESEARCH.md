# Phase 18 Research: Training-Boundary Proof & Gates

**Phase:** 18 — Training-Boundary Proof & Gates (milestone v1.4)
**Goal (ROADMAP):** "Prove the exported CSV is training-usable through the real loader/aligner and guard the boundary with automated gates."
**Requirements:** TRN-01, TRN-02, TRN-03
**Researched:** 2026-12-08

---

## Findings

1. **Loader Metadata Contract (`src/data/loaders/base.py`):**
   - `STANDARD_METADATA_COLUMNS = ["label_raw", "label_binary", "label_multiclass", "protocol_standard", "source_dataset"]`
   - `STANDARD_META_CATEGORIES` (8 categories, `Benign` <-> `0`, others <-> `1`)
   - `STANDARD_PROTOCOLS = ["TCP", "UDP", "ICMP", "OTHER"]`
2. **Canonical Feature Order (`src/features/feature_aligner.py`):**
   - `CIC_IDS2017_ORDERED_FEATURES` defines the exact 77-feature list used by `CaptureStore` and `StreamingInferencePipeline`.
3. **Training Smoke Model (`src/models/supervised_model.py`):**
   - `SupervisedModel(n_estimators=10, max_depth=3)` accepts `X` (`pd.DataFrame` with 77 `CIC_IDS2017_ORDERED_FEATURES` columns) and `y` (`label_binary` `0/1`) via `.fit(X, y)` and `.predict_proba(X)` — zero external dataset downloads or pre-trained binaries required.
4. **Six Boundary Invariants (`TRN-03`):**
   1. No demo/replay rows (if `source` column present, must be `live`; and end-to-end export excludes seeded demo/replay)
   2. No unlabeled rows (`label_multiclass` and `label_binary` non-null)
   3. No predicted-label leakage (`label_source` must be `'operator'`)
   4. Valid label domains (`label_multiclass in STANDARD_META_CATEGORIES`, `label_binary in {0, 1}`, `Benign <-> 0`)
   5. `flow_id` uniqueness (no duplicate `flow_id`s)
   6. Canonical feature count/order (`list(df[CIC_IDS2017_ORDERED_FEATURES].columns) == CIC_IDS2017_ORDERED_FEATURES`, 77 numeric columns)
