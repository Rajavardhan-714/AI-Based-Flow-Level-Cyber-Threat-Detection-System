"""
Unit & Integration Tests for Captured-Data Retraining & Calibration (Phase 20 — RETRAIN-01, RETRAIN-02)
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from src.data.captured_export import REQUIRED_EXPORT_COLUMNS
from src.data.temporal_splitter import SplitLeakageError
from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES
from src.models.captured_retrainer import (
    RetrainConfig,
    calibrate_thresholds_on_val,
    retrain_from_captured_csv,
)


def _write_captured_csv(path, n: int = 30, *, flip_test_labels: bool = False) -> None:
    rows = []
    for i in range(n):
        is_attack = i % 2 == 1
        if flip_test_labels and i >= int(round(n * 0.85)):
            is_attack = not is_attack
        row = {
            "label_raw": "DoS_DDoS" if is_attack else "Benign",
            "label_binary": 1 if is_attack else 0,
            "label_multiclass": "DoS_DDoS" if is_attack else "Benign",
            "protocol_standard": "TCP",
            "source_dataset": "sentinel_captured_v1",
            "flow_id": f"flow-{i:03d}",
            "captured_at": f"2026-12-08T10:{i:02d}:00.000000Z",
            "labeled_at": f"2026-12-08T11:{i:02d}:00.000000Z",
            "label_source": "operator",
            "src_ip": f"10.0.0.{(i // 2) + 1}",
            "dst_ip": "10.0.1.1",
            "src_port": 50000 + i,
            "dst_port": 443,
            "protocol": 6,
            "xgb_prob": 0.9 if is_attack else 0.1,
            "ueba_risk": 0.8 if is_attack else 0.1,
            "fused_risk": 0.92 if is_attack else 0.1,
            "is_threat": 1 if is_attack else 0,
        }
        base_val = 50.0 if is_attack else 1.0
        for j, feat in enumerate(CIC_IDS2017_ORDERED_FEATURES):
            row[feat] = base_val + float((i + j) % 5)
        rows.append(row)
    pd.DataFrame(rows, columns=REQUIRED_EXPORT_COLUMNS).to_csv(path, index=False)


def test_retrain01_writes_staged_artifacts_and_manifest(tmp_path):
    """RETRAIN-01: retrain_from_captured_csv produces joblib artifacts, calibration, and manifest."""
    csv_path = tmp_path / "captured.csv"
    out_dir = tmp_path / "staged"
    _write_captured_csv(csv_path, n=30)

    cfg = RetrainConfig(random_state=42, xgb_n_estimators=15, ueba_n_estimators=15)
    manifest = retrain_from_captured_csv(csv_path, out_dir, config=cfg)

    assert (out_dir / "supervised_xgb.joblib").exists()
    assert (out_dir / "ueba_isoforest.joblib").exists()
    assert (out_dir / "scaler.joblib").exists()
    assert (out_dir / "threshold_calibration.json").exists()
    assert (out_dir / "retrain_manifest.json").exists()
    assert manifest["feature_count"] == 77
    assert manifest["seed"] == 42
    assert len(manifest["dataset_sha256"]) == 64
    assert manifest["train_rows"] + manifest["val_rows"] + manifest["test_rows"] == 30


def test_retrain02_calibration_uses_val_only_with_zero_test_leakage(tmp_path):
    """RETRAIN-02: Modifying test rows never alters val-only threshold calibration."""
    csv_a = tmp_path / "a.csv"
    csv_b = tmp_path / "b.csv"
    _write_captured_csv(csv_a, n=30, flip_test_labels=False)
    _write_captured_csv(csv_b, n=30, flip_test_labels=True)

    cfg = RetrainConfig(random_state=42, xgb_n_estimators=15, ueba_n_estimators=15)
    m_a = retrain_from_captured_csv(csv_a, tmp_path / "out_a", config=cfg)
    m_b = retrain_from_captured_csv(csv_b, tmp_path / "out_b", config=cfg)

    assert m_a["thresholds"]["decision_threshold"] == m_b["thresholds"]["decision_threshold"]
    assert m_a["thresholds"]["suspicious_lower_bound"] == m_b["thresholds"]["suspicious_lower_bound"]
    assert m_a["thresholds"]["suspicious_lower_bound"] < m_a["thresholds"]["decision_threshold"]

    cal_json = json.loads((tmp_path / "out_a" / "threshold_calibration.json").read_text(encoding="utf-8"))
    assert cal_json["model_version"] == m_a["model_id"]


def test_retrain_rejects_baseline_rows_that_leak_into_val_or_test(tmp_path):
    """Baseline rows appended to train must not share a flow_id with captured val/test."""
    csv_path = tmp_path / "captured.csv"
    _write_captured_csv(csv_path, n=30)
    baseline = pd.read_csv(csv_path).iloc[[-1]].copy()

    cfg = RetrainConfig(random_state=42, xgb_n_estimators=15, ueba_n_estimators=15)
    with pytest.raises(SplitLeakageError, match="flow_id overlap"):
        retrain_from_captured_csv(
            csv_path, tmp_path / "out", baseline_df=baseline, config=cfg
        )


def test_calibrate_thresholds_on_val_bounds():
    y = np.array([0, 0, 0, 1, 1, 1])
    scores = np.array([0.1, 0.2, 0.25, 0.7, 0.8, 0.9])
    res = calibrate_thresholds_on_val(y, scores)
    assert res["val_f1"] == 1.0
    assert 0.25 < res["decision_threshold"] <= 0.7
    assert res["suspicious_lower_bound"] < res["decision_threshold"]
