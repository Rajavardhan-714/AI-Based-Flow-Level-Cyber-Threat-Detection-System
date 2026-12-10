"""
Rare-Class Augmentation & Cross-Validated Evaluation Handler.

Solves the README limitation where ultra-rare attack classes (e.g. CIC-IDS2017
"Rare": Heartbleed 8, SQL Injection 15, Infiltration 26) have too few samples
for CTGAN/TVAE training and too few validation samples (1-5) for a reliable
single-split held-out detector AUC.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, pairwise_distances, precision_score, recall_score
from sklearn.model_selection import StratifiedKFold
from sklearn.ensemble import RandomForestClassifier


MIN_GENERATIVE_SAMPLES = 100
MIN_VAL_SAMPLES_FOR_AUC = 10


@dataclass(frozen=True)
class RareClassEvalReport:
    class_name: str
    sample_count: int
    strategy: str
    n_folds: int
    cv_precision: float
    cv_recall: float
    cv_f1: float
    mean_dcr: float
    near_copy_rate: float
    passes_privacy_gate: bool
    passes_eval_gate: bool


def should_use_generative_model(
    class_count: int, min_samples: int = MIN_GENERATIVE_SAMPLES
) -> bool:
    """Return True only when class_count is large enough for CTGAN/TVAE."""
    return int(class_count) >= int(min_samples)


def generate_rare_interpolations(
    X_rare: np.ndarray,
    n_samples: int = 200,
    noise_scale: float = 0.02,
    min_distance_eps: float = 1e-4,
    seed: int = 42,
) -> np.ndarray:
    """
    Generate bounded convex interpolations for ultra-rare classes without CTGAN/TVAE.

    Each synthetic sample is a convex combination of two distinct real rare samples
    (when len(X_rare) >= 2) plus small feature-scaled Gaussian jitter, clamped to the
    observed [min, max] support per feature.
    """
    X_arr = np.asarray(X_rare, dtype=np.float64)
    if X_arr.ndim != 2 or len(X_arr) == 0:
        raise ValueError("X_rare must be a non-empty 2D array")
    if n_samples <= 0:
        return np.empty((0, X_arr.shape[1]), dtype=np.float64)

    rng = np.random.default_rng(seed)
    feat_min = X_arr.min(axis=0)
    feat_max = X_arr.max(axis=0)
    feat_std = np.where(X_arr.std(axis=0) > 0, X_arr.std(axis=0), 1e-3)

    n_real = len(X_arr)
    out = np.empty((n_samples, X_arr.shape[1]), dtype=np.float64)

    for i in range(n_samples):
        if n_real == 1:
            base = X_arr[0].copy()
        else:
            idx_a, idx_b = rng.choice(n_real, size=2, replace=False)
            alpha = float(rng.uniform(0.15, 0.85))
            base = alpha * X_arr[idx_a] + (1.0 - alpha) * X_arr[idx_b]

        jitter = rng.normal(0.0, noise_scale * feat_std)
        candidate = np.clip(base + jitter, feat_min, feat_max)

        # Ensure candidate is not an exact duplicate of any real point
        if n_real >= 1:
            dists = np.linalg.norm(X_arr - candidate, axis=1)
            if float(dists.min()) < min_distance_eps:
                candidate = np.clip(
                    candidate + rng.normal(0.0, max(noise_scale, 0.05) * feat_std),
                    feat_min,
                    feat_max,
                )
        out[i] = candidate

    return out


def augment_rare_dataframe(
    df: pd.DataFrame,
    class_col: str = "MetricGroup",
    target_class: str = "Rare",
    feature_cols: list[str] | None = None,
    n_samples: int = 200,
    seed: int = 42,
) -> pd.DataFrame:
    """Create an augmented DataFrame for an ultra-rare class using convex interpolation."""
    subset = df[df[class_col] == target_class]
    if subset.empty:
        return df.iloc[0:0].copy()

    if feature_cols is None:
        exclude = {"Label", "is_attack", "MetricGroup"}
        feature_cols = [c for c in df.columns if c not in exclude]

    synth_X = generate_rare_interpolations(
        subset[feature_cols].to_numpy(dtype=np.float64),
        n_samples=n_samples,
        seed=seed,
    )
    synth_df = pd.DataFrame(synth_X, columns=feature_cols)
    synth_df[class_col] = target_class
    if "Label" in df.columns:
        synth_df["Label"] = str(subset["Label"].iloc[0])
    if "is_attack" in df.columns:
        synth_df["is_attack"] = 1
    return synth_df.reindex(columns=df.columns)


def evaluate_rare_class_cv(
    X_benign: np.ndarray,
    X_rare: np.ndarray,
    class_name: str = "Rare",
    n_synth_per_fold: int = 100,
    near_copy_threshold: float = 1e-5,
    max_near_copy_rate: float = 0.05,
    seed: int = 42,
) -> RareClassEvalReport:
    """
    Evaluate ultra-rare class detection using stratified K-fold CV and DCR privacy check.

    Avoids unreliable single-split 1-5 sample validation AUCs by pooling across folds.
    """
    X_b = np.asarray(X_benign, dtype=np.float64)
    X_r = np.asarray(X_rare, dtype=np.float64)
    if len(X_r) < 2:
        raise ValueError("Need at least 2 rare samples for cross-validated evaluation")

    n_folds = min(5, len(X_r))
    X_all = np.vstack([X_b, X_r])
    y_all = np.concatenate([np.zeros(len(X_b), dtype=int), np.ones(len(X_r), dtype=int)])

    skf = StratifiedKFold(n_splits=n_folds, shuffle=True, random_state=seed)
    y_true_pooled: list[np.ndarray] = []
    y_pred_pooled: list[np.ndarray] = []
    dcr_means: list[float] = []
    near_copy_rates: list[float] = []

    for fold_idx, (tr_idx, va_idx) in enumerate(skf.split(X_all, y_all)):
        X_tr, y_tr = X_all[tr_idx], y_all[tr_idx]
        X_va, y_va = X_all[va_idx], y_all[va_idx]

        X_tr_rare = X_tr[y_tr == 1]
        synth_rare = generate_rare_interpolations(
            X_tr_rare, n_samples=n_synth_per_fold, seed=seed + fold_idx
        )

        # Privacy check: synthetic rare samples vs training rare samples
        dists = pairwise_distances(synth_rare, X_tr_rare, metric="euclidean")
        min_dists = dists.min(axis=1)
        dcr_means.append(float(np.mean(min_dists)))
        near_copy_rates.append(float(np.mean(min_dists < near_copy_threshold)))

        X_tr_aug = np.vstack([X_tr, synth_rare])
        y_tr_aug = np.concatenate([y_tr, np.ones(len(synth_rare), dtype=int)])

        clf = RandomForestClassifier(
            n_estimators=50,
            class_weight="balanced",
            random_state=seed + fold_idx,
            n_jobs=1,
        )
        clf.fit(X_tr_aug, y_tr_aug)
        preds = clf.predict(X_va)

        y_true_pooled.append(y_va)
        y_pred_pooled.append(preds)

    y_true_cat = np.concatenate(y_true_pooled)
    y_pred_cat = np.concatenate(y_pred_pooled)

    cv_prec = float(precision_score(y_true_cat, y_pred_cat, zero_division=0))
    cv_rec = float(recall_score(y_true_cat, y_pred_cat, zero_division=0))
    cv_f1 = float(f1_score(y_true_cat, y_pred_cat, zero_division=0))
    mean_dcr = float(np.mean(dcr_means))
    near_rate = float(np.mean(near_copy_rates))
    passes_privacy = near_rate <= max_near_copy_rate
    passes_eval = cv_f1 > 0.0 and passes_privacy

    return RareClassEvalReport(
        class_name=class_name,
        sample_count=int(len(X_r)),
        strategy="convex_interpolation_cv",
        n_folds=n_folds,
        cv_precision=cv_prec,
        cv_recall=cv_rec,
        cv_f1=cv_f1,
        mean_dcr=mean_dcr,
        near_copy_rate=near_rate,
        passes_privacy_gate=passes_privacy,
        passes_eval_gate=passes_eval,
    )
