"""
Captured Export Loader & Training-Boundary Gates (Phase 18 — TRN-01..TRN-03)

Validates exported Sentinel capture CSVs against the BaseDatasetLoader metadata
contract, operator-only provenance, and canonical 77-feature CIC-IDS2017 order
before returning (df, X, y) ready for model training.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src.data.loaders.base import (
    STANDARD_METADATA_COLUMNS,
    STANDARD_META_CATEGORIES,
    STANDARD_PROTOCOLS,
)
from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES
from src.service.capture.export import PROVENANCE_COLUMNS

REQUIRED_EXPORT_COLUMNS: list[str] = (
    list(STANDARD_METADATA_COLUMNS)
    + list(PROVENANCE_COLUMNS)
    + list(CIC_IDS2017_ORDERED_FEATURES)
)


class TrainingBoundaryError(ValueError):
    """Raised when an exported training CSV violates a training-boundary invariant."""


def validate_training_export(df: pd.DataFrame) -> None:
    """
    Validate all 6 TRN-03 training-boundary invariants on an exported DataFrame.

    Raises:
        TrainingBoundaryError: With a specific message naming the violated gate.
    """
    if df.empty:
        raise TrainingBoundaryError("Export contains zero rows.")

    missing = [col for col in REQUIRED_EXPORT_COLUMNS if col not in df.columns]
    if missing:
        raise TrainingBoundaryError(
            f"Missing required export columns: {missing[:5]}"
        )

    # 1. Canonical feature count & order drift check
    feat_start = len(STANDARD_METADATA_COLUMNS) + len(PROVENANCE_COLUMNS)
    feat_end = feat_start + len(CIC_IDS2017_ORDERED_FEATURES)
    feature_cols = list(df.columns[feat_start:feat_end])
    if feature_cols != list(CIC_IDS2017_ORDERED_FEATURES):
        raise TrainingBoundaryError(
            "Canonical feature count or order drift detected."
        )

    # 2. No demo or replay rows if source column is present
    if "source" in df.columns:
        non_live = df["source"].astype(str).loc[df["source"].astype(str) != "live"]
        if not non_live.empty:
            raise TrainingBoundaryError(
                f"Demo or replay rows present in training export: {non_live.unique().tolist()}"
            )

    # 3. No unlabeled rows
    for col in ("label_raw", "label_binary", "label_multiclass"):
        if df[col].isna().any():
            raise TrainingBoundaryError(f"Unlabeled rows detected: null values in {col}.")

    # 4. Operator-only provenance (no predicted-label leakage)
    if df["label_source"].isna().any() or not (df["label_source"] == "operator").all():
        bad_sources = df["label_source"].dropna().unique().tolist()
        raise TrainingBoundaryError(
            f"Non-operator label_source detected (predicted-label leakage): {bad_sources}"
        )

    # 5. Valid label & protocol domains
    invalid_cats = sorted(set(df["label_multiclass"].astype(str)) - set(STANDARD_META_CATEGORIES))
    if invalid_cats:
        raise TrainingBoundaryError(
            f"Invalid label_multiclass domain values: {invalid_cats}"
        )

    invalid_protos = sorted(set(df["protocol_standard"].astype(str)) - set(STANDARD_PROTOCOLS))
    if invalid_protos:
        raise TrainingBoundaryError(
            f"Invalid protocol_standard domain values: {invalid_protos}"
        )

    if not set(df["label_binary"].tolist()).issubset({0, 1}):
        raise TrainingBoundaryError("Invalid label_binary values; expected only 0 and 1.")

    benign_mismatch = df[(df["label_multiclass"] == "Benign") & (df["label_binary"] != 0)]
    attack_mismatch = df[(df["label_multiclass"] != "Benign") & (df["label_binary"] != 1)]
    if not benign_mismatch.empty or not attack_mismatch.empty:
        raise TrainingBoundaryError("label_binary does not match label_multiclass domain.")

    # 6. flow_id uniqueness
    if df["flow_id"].isna().any() or not df["flow_id"].is_unique:
        raise TrainingBoundaryError("Duplicate or null flow_id detected in training export.")


def load_captured_export_csv(
    csv_path: str | Path,
) -> tuple[pd.DataFrame, pd.DataFrame, np.ndarray]:
    """
    Load a Phase 16 exported CSV, enforce all training-boundary gates, and return
    ``(df, X_canonical_77, y_binary)`` without manual reshaping.
    """
    df = pd.read_csv(csv_path)
    validate_training_export(df)
    X = df[CIC_IDS2017_ORDERED_FEATURES].astype(np.float32)
    y = df["label_binary"].to_numpy(dtype=np.int64)
    return df, X, y
