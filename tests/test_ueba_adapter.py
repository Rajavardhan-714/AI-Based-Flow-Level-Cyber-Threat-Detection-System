"""
Unit tests for Unsupervised UEBA Benign Adaptation and Quantile Re-Calibration.

Tests:
- Isolation of uncorrupted benign flows from mixed training sets (Task 1).
- Quantile risk re-calibration strictly into [0.0, 1.0] (Task 2).
- Cross-dataset adaptation across all 4 target datasets (Task 3).
"""

import numpy as np
import pandas as pd
import pytest

from src.models.ueba_adapter import TargetUEBAAdapter
from tests.fixtures.synthetic_datasets import (
    generate_mock_cic_ids2018,
    generate_mock_ciciot2023,
    generate_mock_nsl_kdd,
    generate_mock_unsw_nb15,
)


def test_benign_traffic_isolation() -> None:
    """Verify that extract_benign_flows extracts only benign samples."""
    adapter = TargetUEBAAdapter(dataset_name="unsw_nb15")
    df = generate_mock_unsw_nb15(n_rows=100, seed=42)

    benign_df = adapter.extract_benign_flows(df)
    assert len(benign_df) > 0
    assert len(benign_df) < len(df)
    assert (benign_df["label_binary"] == 0).all()

    # Test error raising when no benign flows exist
    df_attacks = df.copy()
    df_attacks["label"] = 1
    with pytest.raises(ValueError, match="No benign flows found"):
        adapter.extract_benign_flows(df_attacks)


def test_risk_recalibration_bounds() -> None:
    """Verify that calibrated risk scores fall strictly within [0.0, 1.0]."""
    adapter = TargetUEBAAdapter(dataset_name="unsw_nb15", n_estimators=30)
    train_df = generate_mock_unsw_nb15(n_rows=120, seed=42)
    test_df = generate_mock_unsw_nb15(n_rows=80, seed=99)

    adapter.fit_target_baseline(train_df)
    assert adapter.is_fitted

    scores = adapter.predict_risk(test_df)
    assert len(scores) == len(test_df)
    assert np.all(scores >= 0.0)
    assert np.all(scores <= 1.0)

    # Test extreme outlier produces high risk score
    outlier_df = test_df.head(5).copy()
    num_cols = outlier_df.select_dtypes(include=np.number).columns
    outlier_df[num_cols] = outlier_df[num_cols] + 1e5
    outlier_scores = adapter.predict_risk(outlier_df)
    assert np.all(outlier_scores >= 0.0)
    assert np.all(outlier_scores <= 1.0)
    assert np.all(outlier_scores > 0.6)

    # Evaluation metrics
    metrics = adapter.evaluate(test_df)
    assert "roc_auc" in metrics
    assert "false_alarm_rate" in metrics
    assert 0.0 <= metrics["false_alarm_rate"] <= 1.0
    assert 0.0 <= metrics["roc_auc"] <= 1.0


@pytest.mark.parametrize(
    "dataset_name,generator",
    [
        ("unsw_nb15", generate_mock_unsw_nb15),
        ("cic_ids2018", generate_mock_cic_ids2018),
        ("nsl_kdd", generate_mock_nsl_kdd),
        ("ciciot2023", generate_mock_ciciot2023),
    ],
)
def test_adapt_all_four_datasets(dataset_name: str, generator) -> None:
    """Verify UEBA adaptation operates without errors on all 4 target datasets."""
    adapter = TargetUEBAAdapter(dataset_name=dataset_name, n_estimators=20)
    train_df = generator(n_rows=80, seed=42)
    test_df = generator(n_rows=50, seed=123)

    adapter.fit_target_baseline(train_df)
    metrics = adapter.evaluate(test_df)

    assert "roc_auc" in metrics
    assert "pr_auc" in metrics
    assert "f1" in metrics
    assert 0.0 <= metrics["roc_auc"] <= 1.0
