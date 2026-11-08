"""
Robust Risk Fusion Module (Phase 10 — ADV-01, ADV-02)

Combines predictions from supervised classifier (e.g. XGBoost) and unsupervised
UEBA anomaly detector using evasion-resilient fusion mechanisms (nonlinear soft-or,
max-pooling, calibrated linear) with optimal threshold calibration to prevent
asymmetric probability suppression under adversarial perturbation.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Sequence

import joblib
import numpy as np
from sklearn.metrics import f1_score, precision_score, recall_score

logger = logging.getLogger(__name__)


class RobustRiskFuser:
    """
    Evasion-resilient risk score fuser with nonlinear combination rules
    and dynamic threshold calibration.
    """

    SUPPORTED_METHODS = ("soft_or", "linear", "max")

    def __init__(
        self,
        weights: dict[str, float] | None = None,
        fusion_method: str = "soft_or",
        threshold: float = 0.5,
    ) -> None:
        """
        Initialize the RobustRiskFuser.

        Args:
            weights: Optional weight dictionary (e.g. {"ueba": 0.3, "supervised": 0.7}).
            fusion_method: Combination strategy: "soft_or", "linear", or "max".
            threshold: Decision boundary for binary classification [0.0, 1.0].
        """
        if fusion_method not in self.SUPPORTED_METHODS:
            raise ValueError(
                f"Unsupported fusion_method '{fusion_method}'. "
                f"Must be one of {self.SUPPORTED_METHODS}."
            )

        self.fusion_method = fusion_method
        self.threshold = float(threshold)

        if weights is None:
            self.weights = {"ueba": 0.3, "supervised": 0.7}
        else:
            total = sum(weights.values())
            if total <= 0:
                raise ValueError("Sum of weights must be positive.")
            self.weights = {k: float(v) / total for k, v in weights.items()}

        logger.info(
            "Initialized RobustRiskFuser: method=%s, threshold=%.3f, weights=%s",
            self.fusion_method,
            self.threshold,
            self.weights,
        )

    def fuse(
        self,
        ueba_scores: np.ndarray | Sequence[float],
        supervised_scores: np.ndarray | Sequence[float],
    ) -> np.ndarray:
        """
        Fuse individual model risk probabilities into unified scores.

        Args:
            ueba_scores: 1D array of UEBA anomaly scores in [0, 1].
            supervised_scores: 1D array of supervised attack probabilities in [0, 1].

        Returns:
            1D numpy array of fused risk scores clipped to [0, 1].
        """
        s_ueba = np.clip(np.asarray(ueba_scores, dtype=np.float32), 0.0, 1.0)
        s_sup = np.clip(np.asarray(supervised_scores, dtype=np.float32), 0.0, 1.0)

        if s_ueba.shape != s_sup.shape:
            raise ValueError(
                f"Shape mismatch: ueba_scores {s_ueba.shape} != supervised_scores {s_sup.shape}"
            )

        if self.fusion_method == "linear":
            w_ueba = self.weights.get("ueba", 0.3)
            w_sup = self.weights.get("supervised", 0.7)
            fused = (s_ueba * w_ueba) + (s_sup * w_sup)
        elif self.fusion_method == "soft_or":
            # Nonlinear soft-or: 1 - (1 - s_sup) * (1 - s_ueba)
            # Retains elevated risk if either subsystem triggers high alert
            fused = 1.0 - (1.0 - s_sup) * (1.0 - s_ueba)
        elif self.fusion_method == "max":
            fused = np.maximum(s_ueba, s_sup)
        else:
            raise ValueError(f"Unknown fusion method '{self.fusion_method}'.")

        return np.clip(fused, 0.0, 1.0)

    def predict(
        self,
        fused_scores: np.ndarray | Sequence[float],
        threshold: float | None = None,
    ) -> np.ndarray:
        """
        Produce binary classifications based on fused scores and threshold.

        Args:
            fused_scores: Fused risk scores in [0, 1].
            threshold: Optional threshold override.

        Returns:
            Binary numpy array of int (1 = attack, 0 = benign).
        """
        tau = self.threshold if threshold is None else float(threshold)
        scores = np.asarray(fused_scores, dtype=np.float32)
        return (scores >= tau).astype(int)

    def calibrate_threshold(
        self,
        val_fused_scores: np.ndarray | Sequence[float],
        val_labels: np.ndarray | Sequence[int],
        metric: str = "f1",
        min_threshold: float = 0.05,
        max_threshold: float = 0.95,
        steps: int = 91,
    ) -> float:
        """
        Find and set the optimal decision threshold on validation data.

        Args:
            val_fused_scores: Fused scores on validation set.
            val_labels: Ground-truth binary labels (1=attack, 0=benign).
            metric: Target metric to maximize ("f1", "precision", or "recall").
            min_threshold: Lower search bound.
            max_threshold: Upper search bound.
            steps: Number of grid search points.

        Returns:
            Best calibrated threshold value.
        """
        scores = np.asarray(val_fused_scores, dtype=np.float32)
        labels = np.asarray(val_labels, dtype=int)

        candidate_taus = np.linspace(min_threshold, max_threshold, steps)
        best_tau = self.threshold
        best_score = -1.0

        for tau in candidate_taus:
            preds = (scores >= tau).astype(int)
            if metric == "f1":
                score = f1_score(labels, preds, zero_division=0)
            elif metric == "precision":
                score = precision_score(labels, preds, zero_division=0)
            elif metric == "recall":
                score = recall_score(labels, preds, zero_division=0)
            else:
                raise ValueError(f"Unsupported calibration metric: '{metric}'")

            if score > best_score:
                best_score = score
                best_tau = float(tau)

        logger.info(
            "Calibrated optimal threshold for %s: tau*=%.4f (score=%.4f)",
            metric,
            best_tau,
            best_score,
        )
        self.threshold = best_tau
        return best_tau

    def save(self, path: str | Path = "saved_models/robust_fusion_model.pkl") -> Path:
        """Serialize RobustRiskFuser to disk."""
        out_p = Path(path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, out_p)
        logger.info("Saved RobustRiskFuser to %s", out_p)
        return out_p

    @classmethod
    def load(cls, path: str | Path) -> "RobustRiskFuser":
        """Load serialized RobustRiskFuser from disk."""
        obj = joblib.load(path)
        if not isinstance(obj, cls):
            raise TypeError(f"Loaded object is of type {type(obj)}, expected {cls}.")
        return obj

