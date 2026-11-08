"""
Unit tests for Supervised Target Transfer Learning Pipeline.

Tests:
- Fresh retraining on target datasets using aligned features (Task 1).
- Warm-start fine-tuning via booster continuation (Task 2).
- Sample efficiency curve evaluation across label budget fractions (Task 3).
"""

from pathlib import Path
import pytest
import numpy as np
import pandas as pd

from src.models.transfer_trainer import TargetTransferTrainer
from tests.fixtures.synthetic_datasets import generate_mock_unsw_nb15

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def unsw_train_test_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate train and test splits for UNSW-NB15 mock data."""
    train_df = generate_mock_unsw_nb15(n_rows=150, seed=42)
    test_df = generate_mock_unsw_nb15(n_rows=80, seed=123)
    return train_df, test_df


def test_retrain_target_model(unsw_train_test_data: tuple[pd.DataFrame, pd.DataFrame]) -> None:
    """Verify fresh target model retraining produces valid metrics."""
    train_df, test_df = unsw_train_test_data
    trainer = TargetTransferTrainer(dataset_name="unsw_nb15", models_dir=PROJECT_ROOT / "saved_models")

    model = trainer.retrain_from_scratch(
        train_df=train_df,
        random_state=42,
        n_estimators=30,
        max_depth=4,
    )
    assert model.is_fitted

    metrics = trainer.evaluate(model, test_df)
    assert "f1" in metrics
    assert "pr_auc" in metrics
    assert "roc_auc" in metrics
    assert 0.0 <= metrics["f1"] <= 1.0
    assert 0.0 <= metrics["pr_auc"] <= 1.0
    assert 0.0 <= metrics["roc_auc"] <= 1.0
    assert metrics["sample_count"] == len(test_df)


def test_warm_start_fine_tuning(unsw_train_test_data: tuple[pd.DataFrame, pd.DataFrame]) -> None:
    """Verify booster continuation fine-tuning adapts pre-trained model."""
    train_df, test_df = unsw_train_test_data
    trainer = TargetTransferTrainer(dataset_name="unsw_nb15", models_dir=PROJECT_ROOT / "saved_models")

    model = trainer.fine_tune_warm_start(
        train_df=train_df,
        additional_trees=15,
        learning_rate=0.05,
        random_state=42,
    )
    assert model.is_fitted
    assert model.model.get_booster().num_boosted_rounds() >= 15

    metrics = trainer.evaluate(model, test_df)
    assert 0.0 <= metrics["f1"] <= 1.0
    assert 0.0 <= metrics["pr_auc"] <= 1.0
    assert 0.0 <= metrics["roc_auc"] <= 1.0


def test_sample_efficiency_curve(unsw_train_test_data: tuple[pd.DataFrame, pd.DataFrame]) -> None:
    """Verify sample efficiency evaluation produces structured curves across fractions."""
    train_df, test_df = unsw_train_test_data
    trainer = TargetTransferTrainer(dataset_name="unsw_nb15", models_dir=PROJECT_ROOT / "saved_models")

    fractions = [0.25, 0.50, 1.00]
    result = trainer.evaluate_sample_efficiency(
        train_df=train_df,
        test_df=test_df,
        fractions=fractions,
        random_state=42,
    )

    assert result["dataset"] == "unsw_nb15"
    assert len(result["curves"]) == len(fractions)
    for curve in result["curves"]:
        assert "fraction" in curve
        assert "train_samples" in curve
        assert "fresh_retrain" in curve
        assert "warm_start" in curve
        assert "delta_f1" in curve
        assert isinstance(curve["delta_f1"], float)

