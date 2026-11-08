"""
Adversarial XGBoost Retraining Pipeline (Phase 10 — ADV-01, ADV-02)

Trains an evasion-hardened XGBoost classifier by blending clean network flows with
centroid-directed adversarial attack instances. Applies robust tree regularization
(restricted depth, L2 leaf weight penalty, column subsampling) to prevent sharp boundary
memorization and safeguard against evasion collapse.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Sequence

import joblib
import numpy as np
import pandas as pd
import xgboost as xgb

from src.features.adversarial_generator import blend_adversarial_dataset

logger = logging.getLogger(__name__)

DEFAULT_ADVERSARIAL_PARAMS: dict[str, Any] = {
    "n_estimators": 200,
    "max_depth": 6,
    "learning_rate": 0.05,
    "min_child_weight": 5,
    "reg_lambda": 2.0,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "random_state": 42,
    "objective": "binary:logistic",
    "eval_metric": "auc",
    "n_jobs": 2,
}


def train_adversarial_xgboost(
    train_df: pd.DataFrame,
    feature_cols: Sequence[str],
    params: dict[str, Any] | None = None,
    blend_ratio: float = 0.5,
    alpha_range: tuple[float, float] = (0.05, 0.35),
    label_col: str = "Label",
    benign_val: str | int = "Benign",
    save_path: str | Path | None = "saved_models/xgb_adversarial_model.joblib",
    random_state: int = 42,
) -> tuple[xgb.XGBClassifier, dict[str, Any]]:
    """
    Train an adversarially regularized XGBoost classifier on blended clean + perturbed data.

    Args:
        train_df: Clean training DataFrame containing network flow features and labels.
        feature_cols: Sequence of numerical feature names used for classification.
        params: Optional hyperparameter overrides for XGBClassifier.
        blend_ratio: Ratio of adversarial attack instances to add relative to clean attacks.
        alpha_range: Perturbation intensity range (min_alpha, max_alpha) sampled uniformly.
        label_col: Name of the label column.
        benign_val: Identifying value for benign traffic in label_col.
        save_path: Optional path to serialize the trained model using joblib.
        random_state: Seed for pseudo-random number generation.

    Returns:
        Tuple of (trained XGBClassifier, training_metadata dictionary).
    """
    logger.info(
        "Initiating adversarial dataset blending: blend_ratio=%.2f, alpha_range=%s",
        blend_ratio,
        alpha_range,
    )

    blended_df = blend_adversarial_dataset(
        train_df=train_df,
        feature_cols=feature_cols,
        blend_ratio=blend_ratio,
        alpha_range=alpha_range,
        random_state=random_state,
    )

    n_clean = len(train_df)
    n_total = len(blended_df)
    n_adversarial = n_total - n_clean

    logger.info(
        "Blended dataset constructed: clean=%d, adversarial=%d, total=%d",
        n_clean,
        n_adversarial,
        n_total,
    )

    # Derive binary target labels (0 = benign, 1 = attack)
    if "is_attack" in blended_df.columns:
        y = blended_df["is_attack"].to_numpy().astype(int)
    elif "label_binary" in blended_df.columns:
        y = blended_df["label_binary"].to_numpy().astype(int)
    elif label_col in blended_df.columns:
        y = (blended_df[label_col] != benign_val).to_numpy().astype(int)
    else:
        raise KeyError(
            f"Could not determine target labels: missing '{label_col}', 'is_attack', or 'label_binary'."
        )

    X = blended_df[list(feature_cols)].to_numpy(dtype=np.float32)

    # Configure robust hyperparameters
    merged_params = dict(DEFAULT_ADVERSARIAL_PARAMS)
    if params:
        merged_params.update(params)

    # Guard against invalid anti-patterns
    if merged_params.get("max_depth", 6) > 6:
        logger.warning(
            "max_depth=%d exceeds recommended bound (<=6) for adversarial robustness.",
            merged_params["max_depth"],
        )
    if merged_params.get("reg_lambda", 2.0) < 1.0:
        logger.warning(
            "reg_lambda=%.2f is lower than recommended bound (>=1.0) for leaf regularization.",
            merged_params["reg_lambda"],
        )

    logger.info("Fitting robust XGBClassifier with parameters: %s", merged_params)
    model = xgb.XGBClassifier(**merged_params)
    model.fit(X, y)

    metadata: dict[str, Any] = {
        "n_clean": n_clean,
        "n_adversarial": n_adversarial,
        "n_total": n_total,
        "blend_ratio": blend_ratio,
        "alpha_range": list(alpha_range),
        "feature_cols": list(feature_cols),
        "params": merged_params,
        "save_path": str(save_path) if save_path else None,
    }

    if save_path:
        out_p = Path(save_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(model, out_p)
        logger.info("Saved hardened XGBoost model to %s", out_p)

    return model, metadata
