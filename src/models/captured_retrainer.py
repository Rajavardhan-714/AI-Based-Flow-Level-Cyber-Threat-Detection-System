"""
Captured-Data Retraining & Val-Only Threshold Calibration (Phase 20 — RETRAIN-01, RETRAIN-02)

Consumes validated captured-export CSVs via load_captured_export_csv() and
split_captured_temporal(), fits StandardScaler + SupervisedModel + UEBAModel
on train only, calibrates thresholds on val only (zero test leakage), and writes
versioned candidate artifacts and manifests to output_dir.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score
from sklearn.preprocessing import StandardScaler

from src.data.captured_export import load_captured_export_csv, validate_training_export
from src.data.temporal_splitter import split_captured_temporal, validate_split_leakage
from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES
from src.models.fusion_model import RiskFuser
from src.models.supervised_model import SupervisedModel
from src.models.ueba_model import UEBAModel
from src.service.capture.model_id import compute_model_id


@dataclass(frozen=True)
class RetrainConfig:
    """Hyperparameters and split policy for captured-data retraining."""

    random_state: int = 42
    xgb_n_estimators: int = 50
    xgb_max_depth: int = 4
    xgb_learning_rate: float = 0.05
    ueba_n_estimators: int = 50
    ueba_contamination: float = 0.05
    group_col: str | None = None
    min_classes_per_split: int = 2


def calibrate_thresholds_on_val(
    y_val: np.ndarray,
    fused_scores: np.ndarray,
) -> dict[str, float]:
    """
    Choose decision_threshold maximizing F1 on the validation split only,
    and derive suspicious_lower_bound strictly below decision_threshold.
    """
    y_arr = np.asarray(y_val, dtype=np.int64)
    scores = np.asarray(fused_scores, dtype=np.float64)
    if y_arr.size == 0 or scores.size != y_arr.size:
        raise ValueError("y_val and fused_scores must be non-empty and equal length.")

    best_thr = 0.5
    best_f1 = -1.0
    for thr in np.linspace(0.1, 0.9, 81):
        preds = (scores >= thr).astype(np.int64)
        score = float(f1_score(y_arr, preds, zero_division=0))
        if score > best_f1:
            best_f1 = score
            best_thr = float(round(float(thr), 4))

    suspicious_lower = round(max(0.05, best_thr * 0.6), 4)
    if suspicious_lower >= best_thr:
        suspicious_lower = round(max(0.01, best_thr - 0.05), 4)

    return {
        "decision_threshold": best_thr,
        "suspicious_lower_bound": suspicious_lower,
        "val_f1": round(best_f1, 6),
    }


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def retrain_from_captured_csv(
    csv_path: str | Path,
    output_dir: str | Path,
    *,
    baseline_df: pd.DataFrame | None = None,
    config: RetrainConfig | None = None,
) -> dict[str, Any]:
    """
    Retrain SupervisedModel + UEBAModel + StandardScaler from a validated captured
    CSV export and emit staged artifacts, calibration, and provenance manifest.
    """
    cfg = config or RetrainConfig()
    src_path = Path(csv_path)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    df, _, _ = load_captured_export_csv(src_path)
    train_df, val_df, test_df = split_captured_temporal(
        df,
        group_col=cfg.group_col,
        min_classes_per_split=cfg.min_classes_per_split,
    )

    if baseline_df is not None and not baseline_df.empty:
        validate_training_export(baseline_df)
        train_df = pd.concat([train_df, baseline_df], ignore_index=True)
        # Baseline rows are historical, so temporal ordering does not apply to them, but
        # they must still never share a flow_id or group with the captured val/test splits.
        validate_split_leakage(
            train_df,
            val_df,
            test_df,
            group_col=cfg.group_col,
            enforce_temporal_order=False,
            min_classes_per_split=cfg.min_classes_per_split,
        )

    X_train = train_df[CIC_IDS2017_ORDERED_FEATURES].to_numpy(dtype=np.float32)
    y_train = train_df["label_binary"].to_numpy(dtype=np.int64)
    X_val = val_df[CIC_IDS2017_ORDERED_FEATURES].to_numpy(dtype=np.float32)
    y_val = val_df["label_binary"].to_numpy(dtype=np.int64)

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_val_scaled = scaler.transform(X_val)

    sup_model = SupervisedModel(
        n_estimators=cfg.xgb_n_estimators,
        max_depth=cfg.xgb_max_depth,
        learning_rate=cfg.xgb_learning_rate,
        random_state=cfg.random_state,
    )
    sup_model.fit(X_train_scaled, y_train)

    benign_mask = y_train == 0
    X_ueba_train = X_train_scaled[benign_mask] if np.any(benign_mask) else X_train_scaled
    ueba_model = UEBAModel(
        contamination=cfg.ueba_contamination,
        n_estimators=cfg.ueba_n_estimators,
        random_state=cfg.random_state,
    )
    ueba_model.fit(X_ueba_train)

    fuser = RiskFuser()
    fused_val = fuser.fuse(
        ueba_model.predict_risk(X_val_scaled),
        sup_model.predict_risk(X_val_scaled),
    )
    calibration = calibrate_thresholds_on_val(y_val, fused_val)

    sup_path = out_dir / "supervised_xgb.joblib"
    ueba_path = out_dir / "ueba_isoforest.joblib"
    scaler_path = out_dir / "scaler.joblib"
    joblib.dump(sup_model, sup_path)
    joblib.dump(ueba_model, ueba_path)
    joblib.dump(scaler, scaler_path)

    model_id = compute_model_id(
        {"xgb": str(sup_path), "ueba": str(ueba_path), "scaler": str(scaler_path)},
        "weighted_fusion",
        calibration["decision_threshold"],
    )
    calibrated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    dataset_sha256 = _file_sha256(src_path)

    threshold_payload = {
        "decision_threshold": calibration["decision_threshold"],
        "suspicious_lower_bound": calibration["suspicious_lower_bound"],
        "val_f1": calibration["val_f1"],
        "model_version": model_id,
        "calibration_date": calibrated_at,
    }
    (out_dir / "threshold_calibration.json").write_text(
        json.dumps(threshold_payload, indent=2), encoding="utf-8"
    )

    manifest = {
        "model_id": model_id,
        "dataset_sha256": dataset_sha256,
        "seed": cfg.random_state,
        "calibrated_at": calibrated_at,
        "train_rows": int(len(train_df)),
        "val_rows": int(len(val_df)),
        "test_rows": int(len(test_df)),
        "feature_count": len(CIC_IDS2017_ORDERED_FEATURES),
        "thresholds": threshold_payload,
        "artifacts": {
            "supervised_xgb": str(sup_path),
            "ueba_isoforest": str(ueba_path),
            "scaler": str(scaler_path),
        },
    }
    (out_dir / "retrain_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return manifest
