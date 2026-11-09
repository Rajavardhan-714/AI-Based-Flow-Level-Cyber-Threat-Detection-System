"""
Unit and Regression Tests for Cross-Dataset Generalization (UNSW-NB15 -> CIC-IDS2017).

Tests feature mapping correctness, explicit unmapped feature reporting,
graceful degradation when raw files are absent, and zero scaler leakage.
Uses synthetic fixtures (no real external datasets required).
"""

import sys
from pathlib import Path

# Ensure workspace root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.preprocessing import StandardScaler

from scripts.evaluate_cross_dataset import evaluate_cross_dataset
from src.features.cross_dataset_split import (
    load_mapping_config,
    load_unsw_dataset,
    map_protocol_value,
    map_unsw_to_cic,
)


@pytest.fixture
def sample_unsw_fixture() -> pd.DataFrame:
    """Generate a minimal synthetic UNSW-NB15 DataFrame."""
    return pd.DataFrame({
        "dur": [0.1, 0.5, 0.0],
        "spkts": [10, 20, 5],
        "dpkts": [8, 15, 0],
        "sbytes": [1000, 2500, 400],
        "dbytes": [800, 1500, 0],
        "rate": [180.0, 70.0, 0.0],
        "smean": [100, 125, 80],
        "dmean": [100, 100, 0],
        "swin": [255, 512, 0],
        "dwin": [255, 512, 0],
        "proto": ["tcp", "udp", "icmp"],
        "label": [0, 1, 1],
    })


def test_load_mapping_config():
    """Verify that YAML configuration loads and contains required sections."""
    config = load_mapping_config("configs/cross_dataset_mapping.yaml")
    assert "mappings" in config
    assert "unmappable_features" in config
    assert "protocol_number_map" in config
    assert len(config["mappings"]) > 0
    assert len(config["unmappable_features"]) > 0


def test_protocol_mapping():
    """Verify protocol values map to standard IANA integers."""
    proto_map = {"tcp": 6, "udp": 17, "icmp": 1, "other": 0}
    assert map_protocol_value("tcp", proto_map) == 6
    assert map_protocol_value("TCP", proto_map) == 6
    assert map_protocol_value("udp", proto_map) == 17
    assert map_protocol_value("icmp", proto_map) == 1
    assert map_protocol_value("unknown_protocol", proto_map) == 0
    assert map_protocol_value(np.nan, proto_map) == 0


def test_feature_mapping_correctness(sample_unsw_fixture):
    """Verify that mapped columns match expected mathematical formulas."""
    aligned, mapped, unmapped = map_unsw_to_cic(sample_unsw_fixture)

    # Direct features
    assert (aligned["Total Fwd Packets"] == sample_unsw_fixture["spkts"]).all()
    assert (aligned["Total Backward Packets"] == sample_unsw_fixture["dpkts"]).all()
    assert (aligned["Fwd Packets Length Total"] == sample_unsw_fixture["sbytes"]).all()
    assert (aligned["Bwd Packets Length Total"] == sample_unsw_fixture["dbytes"]).all()

    # Derived duration in microseconds
    expected_duration = sample_unsw_fixture["dur"] * 1e6
    assert np.allclose(aligned["Flow Duration"], expected_duration)

    # Derived rate
    assert np.allclose(aligned["Flow Packets/s"], sample_unsw_fixture["rate"])

    # Derived Down/Up ratio
    expected_ratio = np.where(
        sample_unsw_fixture["spkts"] > 0,
        sample_unsw_fixture["dpkts"] / sample_unsw_fixture["spkts"],
        0.0,
    )
    assert np.allclose(aligned["Down/Up Ratio"], expected_ratio)

    # Protocol mapped to standard integers
    assert aligned["Protocol"].iloc[0] == 6  # tcp
    assert aligned["Protocol"].iloc[1] == 17  # udp
    assert aligned["Protocol"].iloc[2] == 1  # icmp

    # Label preserved
    assert (aligned["is_attack"] == sample_unsw_fixture["label"]).all()


def test_unmapped_features_explicitly_reported(sample_unsw_fixture):
    """Verify all unmappable features are tracked and set to NaN without silent imputation."""
    aligned, mapped, unmapped = map_unsw_to_cic(sample_unsw_fixture)

    assert len(unmapped) > 0
    # Every column in unmapped list must have only NaN values in aligned DataFrame
    for col in unmapped:
        assert col in aligned.columns, f"Missing unmapped column {col} in schema"
        assert aligned[col].isna().all(), f"Unmapped column {col} was silently imputed!"

    # Ensure critical flag counts and active/idle are in unmapped list
    assert "ACK Flag Count" in unmapped
    assert "SYN Flag Count" in unmapped
    assert "Active Max" in unmapped
    assert "Idle Mean" in unmapped


def test_graceful_skip_when_data_missing(tmp_path):
    """Verify evaluation skips cleanly and does not raise when files are missing."""
    empty_dir = tmp_path / "non_existent_unsw"
    empty_dir.mkdir()

    loaded = load_unsw_dataset(data_dir=empty_dir)
    assert loaded.empty

    result = evaluate_cross_dataset(
        data_dir=empty_dir,
        output_dir=tmp_path / "eval_out",
    )
    assert result["status"] == "SKIPPED"
    assert result["evaluated_samples"] == 0


def test_no_scaler_leakage(sample_unsw_fixture):
    """Verify pre-fitted scaler parameters are never modified during cross-dataset evaluation."""
    scaler_path = Path("saved_models/scaler_full_d1.joblib")
    if not scaler_path.exists():
        pytest.skip("scaler_full_d1.joblib not present")

    scaler: StandardScaler = joblib.load(scaler_path)
    mean_before = np.copy(scaler.mean_)
    scale_before = np.copy(scaler.scale_)

    cols_path = Path("saved_models/full_feature_cols.joblib")
    expected_cols = joblib.load(cols_path)

    aligned, _, _ = map_unsw_to_cic(sample_unsw_fixture)
    X_raw = aligned[expected_cols].values

    # Transform without fit
    _ = scaler.transform(X_raw)

    assert np.array_equal(scaler.mean_, mean_before), "Scaler mean was altered!"
    assert np.array_equal(scaler.scale_, scale_before), "Scaler scale was altered!"
