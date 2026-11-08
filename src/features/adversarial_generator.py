"""
Adversarial Data Generation & Blending Module (Phase 10 — ADV-01, ADV-04)

Implements centroid-directed feature perturbation simulating attacker evasion tactics
by interpolating malicious feature vectors towards the benign training centroid:
    X_adv = (1 - alpha) * X + alpha * mu_benign + epsilon

Maintains ground-truth attack labels (y=1) and blends clean + adversarial samples
for robust model retraining without altering FeatureAligner or v1.1 contracts.
"""

from __future__ import annotations

import logging
from typing import Sequence

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def compute_benign_centroid(
    df: pd.DataFrame,
    feature_cols: Sequence[str],
    label_col: str = "Label",
    benign_val: str | int = "Benign",
) -> np.ndarray:
    """
    Compute the mean feature vector (centroid) across all benign instances.

    Args:
        df: Input DataFrame containing features and label column.
        feature_cols: List of numerical feature column names.
        label_col: Name of the label column.
        benign_val: Value identifying benign flows (e.g. "Benign" or 0).

    Returns:
        1D numpy array representing the benign feature centroid.
    """
    if label_col in df.columns:
        benign_mask = df[label_col] == benign_val
    elif "label_binary" in df.columns:
        benign_mask = df["label_binary"] == 0
    elif "is_attack" in df.columns:
        benign_mask = df["is_attack"] == 0
    else:
        raise KeyError(f"Could not find label column '{label_col}', 'label_binary', or 'is_attack' in DataFrame.")

    benign_df = df[benign_mask]
    if len(benign_df) == 0:
        raise ValueError("No benign samples found to compute centroid.")

    centroid = benign_df[list(feature_cols)].mean(axis=0).values.astype(np.float64)
    # Replace any NaN with 0.0
    centroid = np.nan_to_num(centroid, nan=0.0)
    return centroid


def generate_centroid_perturbations(
    attacks_X: np.ndarray,
    centroid: np.ndarray,
    alpha_range: tuple[float, float] = (0.05, 0.35),
    rng: np.random.Generator | None = None,
    jitter_std: float = 0.01,
) -> np.ndarray:
    """
    Apply centroid-directed linear interpolation to attack feature vectors:
        X_adv = (1 - alpha) * X_orig + alpha * centroid + N(0, jitter_std^2)

    Args:
        attacks_X: 2D numpy array of malicious feature vectors (N, D).
        centroid: 1D numpy array of benign centroid (D,).
        alpha_range: (min_alpha, max_alpha) perturbation intensities to sample uniformly.
        rng: Optional NumPy random Generator for reproducibility.
        jitter_std: Standard deviation of Gaussian jitter added to avoid single-point memorization.

    Returns:
        2D numpy array of perturbed attack vectors (N, D).
    """
    if rng is None:
        rng = np.random.default_rng(42)

    N, D = attacks_X.shape
    if centroid.shape[0] != D:
        raise ValueError(f"Centroid dimension {centroid.shape[0]} does not match attack dimension {D}.")

    # Sample alpha per instance: shape (N, 1)
    alphas = rng.uniform(alpha_range[0], alpha_range[1], size=(N, 1))

    # Vectorized interpolation: (1 - alpha) * X + alpha * centroid
    perturbed = (1.0 - alphas) * attacks_X + alphas * centroid.reshape(1, -1)

    # Optional Gaussian jitter
    if jitter_std > 0:
        noise = rng.normal(0.0, jitter_std, size=(N, D))
        perturbed = perturbed + noise

    return perturbed.astype(np.float32)


def blend_adversarial_dataset(
    train_df: pd.DataFrame,
    feature_cols: Sequence[str],
    blend_ratio: float = 0.5,
    alpha_range: tuple[float, float] = (0.05, 0.35),
    random_state: int = 42,
    jitter_std: float = 0.01,
) -> pd.DataFrame:
    """
    Blend clean flows with centroid-perturbed attack instances to create
    an evasion-hardened training dataset.

    Args:
        train_df: Clean training DataFrame.
        feature_cols: Features to include in modeling.
        blend_ratio: Fraction of malicious samples to generate as adversarial instances
                     relative to the original malicious set (e.g. 0.5 = 50% additional adv attacks).
        alpha_range: Range of perturbation intensities (min, max).
        random_state: Seed for reproducibility.
        jitter_std: Gaussian jitter added to perturbations.

    Returns:
        Augmented DataFrame containing original clean flows + perturbed attack flows.
    """
    rng = np.random.default_rng(random_state)
    feature_cols = list(feature_cols)

    # Identify attack column
    if "is_attack" in train_df.columns:
        is_attack_col = "is_attack"
        attack_mask = train_df["is_attack"] == 1
    elif "label_binary" in train_df.columns:
        is_attack_col = "label_binary"
        attack_mask = train_df["label_binary"] == 1
    elif "Label" in train_df.columns:
        is_attack_col = "Label"
        attack_mask = train_df["Label"] != "Benign"
    else:
        raise KeyError("Could not identify attack column in DataFrame.")

    # 1. Compute benign centroid from training data
    centroid = compute_benign_centroid(train_df, feature_cols)

    # 2. Extract attack samples to perturb
    attack_df = train_df[attack_mask].copy()
    if len(attack_df) == 0:
        return train_df.copy()

    n_adv = int(len(attack_df) * blend_ratio)
    if n_adv <= 0:
        return train_df.copy()

    # Subsample attack instances if blend_ratio < 1.0, or sample with replacement if > 1.0
    adv_base = attack_df.sample(n=n_adv, replace=(blend_ratio > 1.0), random_state=random_state).copy()
    attacks_X = adv_base[feature_cols].values.astype(np.float64)

    # 3. Generate perturbations
    perturbed_X = generate_centroid_perturbations(
        attacks_X=attacks_X,
        centroid=centroid,
        alpha_range=alpha_range,
        rng=rng,
        jitter_std=jitter_std,
    )

    # 4. Construct adversarial dataframe preserving metadata and labels
    adv_df = adv_base.copy()
    adv_df[feature_cols] = perturbed_X

    # Explicitly ensure attack labels remain intact
    if is_attack_col == "is_attack":
        adv_df["is_attack"] = 1
    elif is_attack_col == "label_binary":
        adv_df["label_binary"] = 1

    # Optional marker column for auditing
    adv_df["is_adversarial_sample"] = 1
    clean_df = train_df.copy()
    clean_df["is_adversarial_sample"] = 0

    blended = pd.concat([clean_df, adv_df], axis=0, ignore_index=True)
    return blended

