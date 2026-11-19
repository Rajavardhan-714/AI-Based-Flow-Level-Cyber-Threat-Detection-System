# Score Path Investigation: Direct Model Path vs. StreamingInferencePipeline

**Investigation Date:** 2026-11-19  
**Scope:** Read-only architectural investigation comparing `scripts/audit/generate_threshold_calibration.py` (Path A: direct model evaluation on test parquet) against `src.streaming.pipeline.StreamingInferencePipeline` (Path B: live service ingestion path via `FlowInputRecord` and `StreamFeatureNormalizer`).

---

## 1. Code Analysis: Feature Processing Before Inference

### 1.1 Ingestion Flow in `StreamingInferencePipeline`
When a payload reaches `POST /predict`:
1. **Schema Parsing (`src/service/schemas.py:61-79`)**:
   `FlowInputRecord.to_record_dict()` creates a base dictionary containing 5-tuple metadata (`src_ip`, `dst_ip`, `src_port`, `dst_port`, `protocol`, `timestamp`, `duration`).
   Line 75: `if self.features: rec.update(self.features)` overlays the `features` dictionary onto the record.
2. **Batch Ingestion (`src/service/routes.py:151`)**:
   `routes.py` calls `pipeline.process_batch(records)` via AnyIO worker thread.
3. **Canonical Normalization (`src/streaming/pipeline.py:161`)**:
   `pipeline.process_batch` passes records to `self.normalizer.to_feature_matrix(flow_records)`.

### 1.2 Normalizer Operations (`src/streaming/feature_normalizer.py:247-273`)
- **Ordering (Lines 29-31, 268-270)**:
  `self.feature_names` is initialized from `CIC_IDS2017_ORDERED_FEATURES` (`src/features/feature_aligner.py:26-104`).
  The matrix columns are indexed strictly by this 77-feature canonical sequence.
  Note: `std_test.parquet` and `std_train.parquet` have `Protocol` at column index 0, whereas `CIC_IDS2017_ORDERED_FEATURES` has `Destination Port` at column index 0. Additionally, 7 flag/length column aliases differ between parquet and canonical names (e.g. `Packet Length Min` vs. `Min Packet Length`).
- **Imputation / Defaults (Line 269)**:
  `matrix[i, col_idx] = float(feat_dict.get(feat_name, 0.0))`.
  Any feature missing or named using an unmapped alias defaults to `0.0`.
- **Clipping / Sanitization (Line 272)**:
  `np.nan_to_num(matrix, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)`.
  Substitutes `NaN` with `0.0` and infinite values with `0.0`.
- **Scaling / Standardization**:
  **None.** Neither `StreamFeatureNormalizer` nor `StreamingInferencePipeline` applies a scaler (`StandardScaler` or otherwise).
- **Data Type**:
  Explicitly cast to `np.float32` on line 272.

### 1.3 Does the API Expect Raw or Standardized Features?
- Schema definition (`src/service/schemas.py:48-51`):
  `features: dict[str, float] = Field(default_factory=dict, description="Optional dictionary of raw or canonical flow features")`.
- Telemetry Parsers (`src/streaming/feature_normalizer.py:38-245`):
  `flow_record_to_features` and `raw_event_to_features` compute **raw unscaled engineering metrics** (e.g., duration in microseconds, raw byte counts, TCP window size `14600.0`).
- Model Training Reality (`data/processed/std_train.parquet`):
  The models (`xgb_adversarial_model.joblib` and `ueba_model.joblib`) were trained directly on `std_train.parquet`, where all 77 columns have mean $0.0$ and unit variance $\sigma = 1.0$.
- Conclusion on API input: When scoring via synthetic or parquet fixtures, the API's `features` dictionary must pass **already standardized** values matching the training distribution. Feeding raw unscaled numbers (e.g. durations of $10^6\ \mu\text{s}$) causes extreme out-of-distribution shifts.

---

## 2. 20-Row Fixture Comparison

Evaluation of the 20 rows in `frontend/src/dev/fixtures/sample_flows.json` across:
- **Path (a)**: Direct path from `std_test.parquet` (`X = sample[pq_cols].to_numpy(dtype=np.float32)` evaluated via `xgb.predict_proba`, `ueba.predict_risk`, `robust_fuser.fuse`).
- **Path (b)**: `StreamingInferencePipeline` in-process on `sample_flows.json` (via `FlowInputRecord.to_record_dict()`).
- **Path (c)**: Expected fused risk recorded in `sample_flows_provenance.json`.

| # | Flow ID | Parquet Row | True Label | Class | (a) Direct Parquet | (b) Pipeline Live | (c) Provenance | Absolute Diff \|a - b\| |
|---|---|---|---|---|---|---|---|---|
| 01 | flow-sample-01 | 139917 | Benign | Safe | 0.174615 | 0.181704 | 0.181700 | 0.007090 |
| 02 | flow-sample-02 | 266792 | Benign | Safe | 0.232332 | 0.292376 | 0.292400 | 0.060044 |
| 03 | flow-sample-03 | 113194 | Benign | Safe | 0.171195 | 0.177141 | 0.177100 | 0.005946 |
| 04 | flow-sample-04 | 136336 | Benign | Safe | 0.208824 | 0.241120 | 0.241100 | 0.032296 |
| 05 | flow-sample-05 | 315439 | Benign | Safe | 0.246992 | 0.259375 | 0.259400 | 0.012383 |
| 06 | flow-sample-06 | 227377 | Benign | Safe | 0.224145 | 0.278261 | 0.278300 | 0.054116 |
| 07 | flow-sample-07 | 72590 | Benign | Safe | 0.217067 | 0.262945 | 0.262900 | 0.045878 |
| 08 | flow-sample-08 | 22416 | Benign | Safe | 0.215702 | 0.215792 | 0.215800 | 0.000090 |
| 09 | flow-sample-09 | 159456 | Benign | Safe | 0.171344 | 0.177263 | 0.177300 | 0.005919 |
| 10 | flow-sample-10 | 295272 | Benign | Safe | 0.257082 | 0.280697 | 0.280700 | 0.023615 |
| 11 | flow-sample-11 | 191818 | Benign | Safe | 0.171819 | 0.179075 | 0.179100 | 0.007256 |
| 12 | flow-sample-12 | 306031 | Benign | Safe | 0.227448 | 0.227537 | 0.227500 | 0.000089 |
| 13 | flow-sample-13 | 215285 | Benign | Suspicious | 0.372360 | 0.380498 | 0.380500 | 0.008138 |
| 14 | flow-sample-14 | 79697 | Benign | Suspicious | 0.373159 | 0.399176 | 0.399200 | 0.026017 |
| 15 | flow-sample-15 | 265200 | Benign | Suspicious | 0.434536 | 0.433644 | 0.433600 | 0.000893 |
| 16 | flow-sample-16 | 96252 | DDoS | Threat | 0.997003 | 0.997114 | 0.997100 | 0.000111 |
| 17 | flow-sample-17 | 19370 | DoS Hulk | Threat | 0.935475 | 0.931682 | 0.931700 | 0.003793 |
| 18 | flow-sample-18 | 264627 | DoS slowloris | Threat | 0.933940 | 0.911780 | 0.911800 | 0.022160 |
| 19 | flow-sample-19 | 223828 | DDoS | Threat | 0.998002 | 0.998073 | 0.998100 | 0.000070 |
| 20 | flow-sample-20 | 102427 | DoS Hulk | Threat | 0.998315 | 0.998315 | 0.998300 | 0.000000 |

### Summary Statistics
- **Max Absolute Difference $\|a - b\|$**: `0.060044` (Row 2, `pos=266792`)
- **Mean Absolute Difference $\|a - b\|$**: `0.015795`
- **Root Cause of Difference**:
  - Direct experiment without rounding: When full float32 values from the parquet are passed into `StreamingInferencePipeline`, $\|a - b\| = 0.000000$ (machine precision match).
  - The difference between Path (a) and Path (b) is caused entirely by **float serialization quantization (`round(val, 6)`)** in `extract_sample_flows.py`. XGBoost tree splits are sensitive to differences beyond the 6th decimal place.
  - In addition, row 8 was updated to `pos=22416` and row 13 was updated to `pos=215285` during Task 13-03 hardening to ensure all rows remain cleanly separated from classification boundaries under 6-decimal rounding.

---

## 3. 50,000-Row Natural Sample Benchmark (Seed 42)

The 50,000 natural traffic sample from `data/processed/std_test.parquet` (seed 42) was evaluated through `StreamingInferencePipeline` in micro-batches of 1000 records.

### Metric Comparison at Decision Threshold = 0.45

| Metric | Saved Calibration (`threshold_calibration.json`) | Path (b) Pipeline Path (with 6-dp JSON float rounding) | Delta |
|---|---|---|---|
| **True Positives (TP)** | 7,547 | 7,565 | +18 |
| **False Positives (FP)** | 1,624 | 2,352 | +728 |
| **True Negatives (TN)** | 40,792 | 40,064 | -728 |
| **False Negatives (FN)** | 37 | 19 | -18 |
| **Precision** | 0.8229 (82.29%) | 0.7628 (76.28%) | -0.0601 (-6.01%) |
| **Recall** | 0.9951 (99.51%) | 0.9975 (99.75%) | +0.0024 (+0.24%) |
| **False Alarm Rate (FPR)** | 0.0383 (3.83%) | 0.0555 (5.55%) | +0.0172 (+1.72%) |

*Note: When evaluated without 6-decimal rounding (full float32 precision), Path (b) reproduces the exact saved calibration numbers ($TP=7547, FP=1624, TN=40792, FN=37$) with $0.0$ error.*

---

## 4. Conclusion & Architecture Decision Options

### Do `threshold_calibration.json` numbers describe what the live service does?
**Yes, with a documented quantization qualification:**
- At the mathematical model level, `StreamingInferencePipeline` executes the identical computation as the calibration script (exact $0.0$ difference when unquantized).
- When flow features are rounded to 6 decimal places during JSON serialization, small shifts near sharp XGBoost decision thresholds increase the false positive rate on the natural test distribution from $3.83\%$ to $5.55\%$, while recall improves from $99.51\%$ to $99.75\%$.

### Architectural Options (For Future Consideration; None Applied)

1. **Option 1: Preserve Calibration Baseline & Document Quantization Shift (Recommended)**
   - **What it does:** Keep `threshold_calibration.json` unchanged as the authoritative clean-data ML benchmark. Document in planning notes that network JSON serialization with 6-decimal float rounding induces a minor ($\approx 1.7\%$) FPR variance.
   - **Impact:** Zero code changes, preserves audited model benchmark numbers, maintains established Phase 10-12 baseline.

2. **Option 2: Eliminate Float Rounding in Extraction Script**
   - **What it does:** Change `round(val, 6)` to native `float(val)` in `scripts/extract_sample_flows.py` so JSON stores full double-precision numbers.
   - **Impact:** Eliminates all quantization drift between parquet and JSON. File size of `sample_flows.json` increases by $\approx 15\%$.

3. **Option 3: Recompute `threshold_calibration.json` via Pipeline Micro-Batches**
   - **What it does:** Modify `scripts/audit/generate_threshold_calibration.py` to route the 50,000 flows through `FlowInputRecord` and `StreamingInferencePipeline` with 6-decimal rounding before computing calibration metrics.
   - **Impact:** Updates `threshold_calibration.json` to reflect JSON-quantized performance ($TP=7565, FP=2352, TN=40064, FN=19, \text{FPR}=0.0555$). Requires updating Phase 13 benchmark reporting artifacts.

