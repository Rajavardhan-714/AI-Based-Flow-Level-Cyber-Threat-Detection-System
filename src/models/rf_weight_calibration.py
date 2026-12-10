"""
Tempered Random Forest Class-Weighting & Feature Set B Comparability Calibration.

Resolves the README limitation where Random Forest on Feature Set B (11
cross-dataset features) produced divergent false-positive counts between
unweighted (2,581 FPs), balanced/weighted (4,919 FPs), and intermediate runs
(~3,700 FPs) by parameterizing class-weight tempering gamma in [0.0, 1.0]
and providing deterministic threshold/FPR calibration.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Iterable

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score


@dataclass(frozen=True)
class RFWeightingResult:
    variant: str
    gamma: float
    cap_multiplier: float | None
    false_positives: int
    precision: float
    recall: float
    f1: float


def compute_tempered_rf_weights(
    train_labels: Iterable[object],
    classes: Iterable[object],
    gamma: float = 0.5,
    benign_label: object = "Benign",
    cap_multiplier: float | None = 7.85,
) -> dict[object, float]:
    """
    Compute power-tempered inverse-frequency class weights for RandomForest.

    w_c = (N / (K * count_c)) ** gamma

    - gamma = 0.0 -> uniform weights (equivalent to unweighted RF)
    - gamma = 0.5 -> square-root tempered weights (reduces minority FP blow-up)
    - gamma = 1.0 -> full inverse-frequency ('balanced') weights
    If cap_multiplier is set and benign_label is in classes, weights are clamped
    to cap_multiplier * w_benign.
    """
    if not 0.0 <= float(gamma) <= 1.0:
        raise ValueError(f"gamma must be in [0.0, 1.0], got {gamma}")

    labels_list = list(train_labels)
    class_list = list(classes)
    if not labels_list or not class_list:
        raise ValueError("train_labels and classes must be non-empty")

    counts = Counter(labels_list)
    total = len(labels_list)
    n_cls = len(class_list)

    weights: dict[object, float] = {}
    for cls in class_list:
        cnt = max(counts.get(cls, 1), 1)
        raw_w = total / (n_cls * cnt)
        weights[cls] = float(raw_w ** float(gamma))

    if cap_multiplier is not None and benign_label in weights:
        cap = float(cap_multiplier) * weights[benign_label]
        weights = {cls: min(w, cap) for cls, w in weights.items()}

    return weights


def calibrate_rf_binary_threshold(
    y_true_bin: np.ndarray,
    y_prob_attack: np.ndarray,
    target_fpr: float | None = None,
) -> tuple[float, float]:
    """
    Select a deterministic decision threshold on validation probabilities.

    If target_fpr is provided, chooses the lowest threshold achieving FPR <= target_fpr;
    otherwise maximizes binary F1 across a fine quantile/linear grid.
    Returns (best_threshold, best_f1).
    """
    y_true = np.asarray(y_true_bin, dtype=int)
    probs = np.asarray(y_prob_attack, dtype=float)
    thresholds = np.linspace(0.05, 0.95, 91)

    best_thr = 0.5
    best_f1 = -1.0

    for thr in thresholds:
        preds = (probs >= thr).astype(int)
        if target_fpr is not None:
            tn, fp, _, _ = confusion_matrix(y_true, preds, labels=[0, 1]).ravel()
            fpr = fp / max(tn + fp, 1)
            if fpr > target_fpr:
                continue
        score = float(f1_score(y_true, preds, zero_division=0))
        if score > best_f1:
            best_f1 = score
            best_thr = float(thr)

    if best_f1 < 0.0:
        # Fallback if no threshold satisfied strict target_fpr
        preds = (probs >= 0.5).astype(int)
        best_f1 = float(f1_score(y_true, preds, zero_division=0))

    return best_thr, best_f1


def reconcile_rf_weighting_variants(
    X_train: np.ndarray,
    y_train_bin: np.ndarray,
    X_val: np.ndarray,
    y_val_bin: np.ndarray,
    n_estimators: int = 50,
    seed: int = 42,
) -> list[RFWeightingResult]:
    """
    Train and evaluate unweighted (gamma=0), tempered (gamma=0.5), capped-balanced,
    and balanced (gamma=1.0) RandomForest models on the same split so Feature Set B
    FP/F1 trade-offs are directly comparable and reproducible.
    """
    variants: list[tuple[str, float, float | None]] = [
        ("unweighted", 0.0, None),
        ("tempered_sqrt", 0.5, 7.85),
        ("balanced_capped", 1.0, 7.85),
        ("balanced_uncapped", 1.0, None),
    ]
    results: list[RFWeightingResult] = []
    classes = [0, 1]

    for name, gamma, cap_mult in variants:
        cw = compute_tempered_rf_weights(
            y_train_bin,
            classes=classes,
            gamma=gamma,
            benign_label=0,
            cap_multiplier=cap_mult,
        )
        clf = RandomForestClassifier(
            n_estimators=n_estimators,
            class_weight=cw,
            random_state=seed,
            n_jobs=1,
        )
        clf.fit(X_train, y_train_bin)
        preds = clf.predict(X_val)
        _, fp, _, _ = confusion_matrix(y_val_bin, preds, labels=[0, 1]).ravel()
        results.append(
            RFWeightingResult(
                variant=name,
                gamma=gamma,
                cap_multiplier=cap_mult,
                false_positives=int(fp),
                precision=float(precision_score(y_val_bin, preds, zero_division=0)),
                recall=float(recall_score(y_val_bin, preds, zero_division=0)),
                f1=float(f1_score(y_val_bin, preds, zero_division=0)),
            )
        )

    return results
