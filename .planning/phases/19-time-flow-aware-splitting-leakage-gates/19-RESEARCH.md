# Phase 19 Research: Time/Flow-Aware Splitting & Leakage Gates

**Phase:** 19 — Time/Flow-Aware Splitting & Leakage Gates (milestone v1.5)
**Requirements:** SPLIT-01, SPLIT-02
**Researched:** 2026-12-08

---

## Findings

1. **Existing Splitter (`src/data/splitters.py`):** Uses `train_test_split(..., stratify=...)` for static benchmark datasets. Captured production traffic is time-ordered (`captured_at` UTC ISO-8601) and grouped by `flow_id` / `src_ip`, so random stratified splitting would leak future flows and correlated bursts across train/val/test.
2. **Input Contract (`src/data/captured_export.py`):** `load_captured_export_csv` / `validate_training_export` already guarantees `flow_id` uniqueness, valid `label_binary` / `label_multiclass`, operator-only `label_source`, and 77 canonical `CIC_IDS2017_ORDERED_FEATURES`.
3. **Temporal & Group Splitting Strategy:**
   - Sort deterministically by `(pd.to_datetime(captured_at, utc=True), flow_id)`.
   - Chronological mode (`group_col=None`): slice at `train_ratio` / `val_ratio` / `test_ratio` boundaries so `max(train.captured_at) <= min(val.captured_at)` and `max(val.captured_at) <= min(test.captured_at)`.
   - Group-aware mode (`group_col="src_ip"`): order groups by earliest `captured_at` and assign whole groups to splits so no group spans two splits.
4. **Leakage Gates (`SPLIT-02`):** `validate_split_leakage` enforces non-empty splits, zero `flow_id` overlap, zero `group_col` overlap (when specified), temporal ordering, and minimum class presence (`min_classes_per_split`).
