"""
Unit tests for Adversarial Trainer and Robust Risk Fuser (Phase 10 — ADV-01, ADV-02)
"""

from pathlib import Path
import tempfile

import joblib
import numpy as np
import pandas as pd
import pytest
import xgboost as xgb

from src.models.adversarial_trainer import (
    DEFAULT_ADVERSARIAL_PARAMS,
    train_adversarial_xgboost,
)
from src.models.robust_fusion import RobustRiskFuser


@pytest.fixture
def synthetic_training_df():
    """Generates synthetic flow dataframe for testing trainer."""
    rng = np.random.default_rng(42)
    n_benign = 120
    n_attack = 60

    benign_X = rng.normal(loc=5.0, scale=1.0, size=(n_benign, 6))
    benign_df = pd.DataFrame(benign_X, columns=[f"feat_{i}" for i in range(6)])
    benign_df["Label"] = "Benign"
    benign_df["is_attack"] = 0

    attack_X = rng.normal(loc=25.0, scale=2.0, size=(n_attack, 6))
    attack_df = pd.DataFrame(attack_X, columns=[f"feat_{i}" for i in range(6)])
    attack_df["Label"] = "Botnet"
    attack_df["is_attack"] = 1

    return pd.concat([benign_df, attack_df], ignore_index=True)


def test_adversarial_training_pipeline(synthetic_training_df):
    """train_adversarial_xgboost fits model on blended data and converges."""
    feature_cols = [f"feat_{i}" for i in range(6)]

    with tempfile.TemporaryDirectory() as tmpdir:
        save_path = Path(tmpdir) / "test_xgb.joblib"
        model, meta = train_adversarial_xgboost(
            train_df=synthetic_training_df,
            feature_cols=feature_cols,
            params={"n_estimators": 20, "max_depth": 4},
            blend_ratio=0.5,
            alpha_range=(0.05, 0.25),
            save_path=save_path,
            random_state=42,
        )

        assert isinstance(model, xgb.XGBClassifier)
        assert meta["n_adversarial"] > 0
        assert meta["n_total"] == len(synthetic_training_df) + meta["n_adversarial"]
        assert save_path.exists()

        # Check prediction on sample data
        preds = model.predict(synthetic_training_df[feature_cols].to_numpy())
        assert len(preds) == len(synthetic_training_df)
        assert set(preds).issubset({0, 1})


def test_regularization_hyperparameters():
    """Verify default adversarial parameters conform to robustness rules."""
    params = DEFAULT_ADVERSARIAL_PARAMS
    assert params["max_depth"] <= 6
    assert params["reg_lambda"] >= 2.0
    assert params["min_child_weight"] >= 3
    assert params["colsample_bytree"] <= 0.8


def test_model_artifact_serialization(synthetic_training_df):
    """Hardened model serializes and loads cleanly with identical predictions."""
    feature_cols = [f"feat_{i}" for i in range(6)]
    with tempfile.TemporaryDirectory() as tmpdir:
        save_path = Path(tmpdir) / "test_serialize.joblib"
        model, _ = train_adversarial_xgboost(
            train_df=synthetic_training_df,
            feature_cols=feature_cols,
            params={"n_estimators": 15, "max_depth": 3},
            save_path=save_path,
        )

        loaded_model = joblib.load(save_path)
        X_test = synthetic_training_df[feature_cols].to_numpy()
        probs_orig = model.predict_proba(X_test)
        probs_loaded = loaded_model.predict_proba(X_test)

        np.testing.assert_allclose(probs_orig, probs_loaded, atol=1e-6)


def test_robust_risk_fuser_initialization():
    """RobustRiskFuser initializes with normalized weights and valid methods."""
    fuser = RobustRiskFuser(weights={"ueba": 1.0, "supervised": 3.0}, fusion_method="soft_or")
    assert np.isclose(fuser.weights["ueba"], 0.25)
    assert np.isclose(fuser.weights["supervised"], 0.75)
    assert fuser.fusion_method == "soft_or"

    with pytest.raises(ValueError):
        RobustRiskFuser(fusion_method="unsupported_method")


def test_robust_fusion_scoring():
    """Nonlinear soft-or retains high risk if either model detects attack."""
    fuser_soft_or = RobustRiskFuser(fusion_method="soft_or")
    fuser_linear = RobustRiskFuser(fusion_method="linear", weights={"ueba": 0.5, "supervised": 0.5})

    # Suppose supervised is 0.9, but perturbed sample drops UEBA to 0.1
    s_ueba = np.array([0.1])
    s_sup = np.array([0.9])

    score_soft_or = fuser_soft_or.fuse(s_ueba, s_sup)
    score_linear = fuser_linear.fuse(s_ueba, s_sup)

    # soft-or: 1 - (1 - 0.9) * (1 - 0.1) = 1 - 0.1 * 0.9 = 0.91
    assert np.isclose(score_soft_or[0], 0.91)
    # linear: 0.5 * 0.1 + 0.5 * 0.9 = 0.50
    assert np.isclose(score_linear[0], 0.50)
    assert score_soft_or[0] > score_linear[0]


def test_optimal_threshold_calibration():
    """calibrate_threshold finds the threshold that maximizes F1."""
    fuser = RobustRiskFuser()
    # True labels: 0, 0, 1, 1, 1
    labels = np.array([0, 0, 1, 1, 1])
    # Scores: 0.1, 0.4, 0.45, 0.7, 0.9
    scores = np.array([0.1, 0.4, 0.45, 0.7, 0.9])

    best_tau = fuser.calibrate_threshold(scores, labels, metric="f1")
    # A threshold around 0.42 to 0.45 classifies all 3 attacks correctly with 0 false positives
    preds = fuser.predict(scores, threshold=best_tau)
    assert preds[0] == 0
    assert preds[1] == 0
    assert (preds[2:] == 1).all()


def test_robust_risk_fuser_serialization():
    """RobustRiskFuser saves and loads accurately."""
    fuser = RobustRiskFuser(weights={"ueba": 0.4, "supervised": 0.6}, fusion_method="soft_or", threshold=0.42)
    with tempfile.TemporaryDirectory() as tmpdir:
        save_path = Path(tmpdir) / "robust_fuser.pkl"
        fuser.save(save_path)
        loaded = RobustRiskFuser.load(save_path)

        assert loaded.fusion_method == "soft_or"
        assert np.isclose(loaded.threshold, 0.42)
        assert np.isclose(loaded.weights["ueba"], 0.4)

