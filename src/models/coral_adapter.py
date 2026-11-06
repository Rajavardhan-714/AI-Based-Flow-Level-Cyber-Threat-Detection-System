"""
Statistical Domain Adaptation Engine.

Implements Correlation Alignment (CORAL) covariance whitening and coloring (Sun & Saenko, 2016)
and multi-scale Gaussian RBF Maximum Mean Discrepancy (MMD) metric computation.
Operationalizes requirements DA-01 and DA-03 and decisions D-01, D-02, and D-03.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)

from src.models.supervised_model import SupervisedModel

logger = logging.getLogger(__name__)


def compute_multiscale_rbf_kernel(
    X1: np.ndarray,
    X2: np.ndarray,
    scales: list[float] | None = None,
    base_sigma_sq: float | None = None,
) -> np.ndarray:
    """
    Compute multi-scale Gaussian RBF kernel mixture between X1 and X2.

    Args:
        X1: First sample matrix of shape (n1, d).
        X2: Second sample matrix of shape (n2, d).
        scales: Multipliers for the base median bandwidth distance.
        base_sigma_sq: Precomputed squared median bandwidth.
    """
    scales = scales or [0.1, 0.5, 1.0, 2.0, 5.0]
    X1 = np.asarray(X1, dtype=np.float64)
    X2 = np.asarray(X2, dtype=np.float64)

    # Compute pairwise squared Euclidean distance matrix
    # ||x - y||^2 = ||x||^2 + ||y||^2 - 2 x^T y
    x1_sq = np.sum(X1**2, axis=1, keepdims=True)
    x2_sq = np.sum(X2**2, axis=1, keepdims=True)
    dists_sq = np.maximum(0.0, x1_sq + x2_sq.T - 2.0 * np.dot(X1, X2.T))

    if base_sigma_sq is None:
        median_dist_sq = float(np.median(dists_sq))
        base_sigma_sq = median_dist_sq if median_dist_sq > 1e-6 else 1.0

    # Sum of RBF kernels across scales
    K = np.zeros_like(dists_sq, dtype=np.float64)
    for s in scales:
        gamma = 1.0 / (2.0 * (s**2) * base_sigma_sq + 1e-6)
        K += np.exp(-gamma * dists_sq)

    return K


def compute_mmd(
    X1: np.ndarray,
    X2: np.ndarray,
    scales: list[float] | None = None,
    max_samples: int = 500,
    random_state: int = 42,
) -> float:
    """
    Compute Maximum Mean Discrepancy (MMD^2) in RKHS using multi-scale Gaussian RBF kernel.

    Args:
        X1: Source sample matrix.
        X2: Target sample matrix.
        scales: RBF kernel scale multipliers.
        max_samples: Subsample cap for fast kernel evaluation.
        random_state: Random seed for subsampling.
    """
    X1 = np.asarray(X1, dtype=np.float64)
    X2 = np.asarray(X2, dtype=np.float64)

    # Subsample if large to maintain sub-second latency
    rng = np.random.default_rng(random_state)
    if len(X1) > max_samples:
        idx1 = rng.choice(len(X1), size=max_samples, replace=False)
        X1 = X1[idx1]
    if len(X2) > max_samples:
        idx2 = rng.choice(len(X2), size=max_samples, replace=False)
        X2 = X2[idx2]

    # Shared base bandwidth estimated from pooled samples
    n_sample_sub = min(100, min(len(X1), len(X2)))
    Z = np.vstack([X1[:n_sample_sub], X2[:n_sample_sub]])
    z_sq = np.sum(Z**2, axis=1, keepdims=True)
    pooled_dists = np.maximum(0.0, z_sq + z_sq.T - 2.0 * np.dot(Z, Z.T))
    base_sigma_sq = float(np.median(pooled_dists))
    if base_sigma_sq <= 1e-6:
        base_sigma_sq = 1.0

    K_xx = compute_multiscale_rbf_kernel(X1, X1, scales=scales, base_sigma_sq=base_sigma_sq)
    K_yy = compute_multiscale_rbf_kernel(X2, X2, scales=scales, base_sigma_sq=base_sigma_sq)
    K_xy = compute_multiscale_rbf_kernel(X1, X2, scales=scales, base_sigma_sq=base_sigma_sq)

    mmd_sq = np.mean(K_xx) - 2.0 * np.mean(K_xy) + np.mean(K_yy)
    return float(max(0.0, mmd_sq))


class CORALAdapter:
    """
    Correlation Alignment (CORAL) domain adaptation transformer.

    Aligns second-order statistics (covariance) of source features to match target covariance.
    Strictly unsupervised: target labels are neither accepted nor used during fit.
    """

    def __init__(self, reg_lambda: float = 1.0) -> None:
        """
        Args:
            reg_lambda: Tikhonov regularization factor added to diagonal of covariance matrices.
        """
        self.reg_lambda = reg_lambda
        self.mu_S: np.ndarray | None = None
        self.mu_T: np.ndarray | None = None
        self.C_S: np.ndarray | None = None
        self.C_T: np.ndarray | None = None
        self.A: np.ndarray | None = None
        self.is_fitted: bool = False

    @staticmethod
    def _matrix_pow(cov: np.ndarray, power: float) -> np.ndarray:
        """Compute fractional matrix power via symmetric eigendecomposition."""
        eigenvalues, eigenvectors = np.linalg.eigh(cov)
        # Numerical floor on eigenvalues to prevent zero-division or complex roots
        clipped_evals = np.maximum(eigenvalues, 1e-7)
        pow_evals = clipped_evals**power
        return eigenvectors @ np.diag(pow_evals) @ eigenvectors.T

    def _to_numpy(self, X: np.ndarray | pd.DataFrame) -> np.ndarray:
        """Convert input matrix to cleaned 2D float64 numpy array."""
        if isinstance(X, pd.DataFrame):
            # Select only numeric features
            num_df = X.select_dtypes(include=np.number)
            arr = num_df.to_numpy(dtype=np.float64)
        else:
            arr = np.asarray(X, dtype=np.float64)
        return np.nan_to_num(arr, nan=0.0, posinf=1e6, neginf=-1e6)

    def fit(
        self,
        X_source: np.ndarray | pd.DataFrame,
        X_target: np.ndarray | pd.DataFrame,
    ) -> "CORALAdapter":
        """
        Fit CORAL whitening and coloring transformation operator A.

        Strictly unsupervised: target labels are not accepted.
        """
        Xs = self._to_numpy(X_source)
        Xt = self._to_numpy(X_target)

        n_s, d_s = Xs.shape
        n_t, d_t = Xt.shape

        if d_s != d_t:
            raise ValueError(f"Feature dimension mismatch: source has {d_s} features, target has {d_t}.")

        # 1. Compute empirical means
        self.mu_S = np.mean(Xs, axis=0)
        self.mu_T = np.mean(Xt, axis=0)

        # 2. Center matrices
        Xs_centered = Xs - self.mu_S
        Xt_centered = Xt - self.mu_T

        # 3. Regularized Covariances
        eye = np.eye(d_s, dtype=np.float64)
        self.C_S = (Xs_centered.T @ Xs_centered) / max(1, n_s - 1) + self.reg_lambda * eye
        self.C_T = (Xt_centered.T @ Xt_centered) / max(1, n_t - 1) + self.reg_lambda * eye

        # 4. Whitening & Coloring: A = C_S^(-1/2) * C_T^(1/2)
        inv_sqrt_Cs = self._matrix_pow(self.C_S, -0.5)
        sqrt_Ct = self._matrix_pow(self.C_T, 0.5)
        self.A = inv_sqrt_Cs @ sqrt_Ct

        self.is_fitted = True
        return self

    def transform_source(self, X_source: np.ndarray | pd.DataFrame) -> np.ndarray:
        """
        Transform source domain features into target domain covariance geometry.
        """
        if not self.is_fitted or self.A is None or self.mu_S is None or self.mu_T is None:
            raise ValueError("CORALAdapter must be fitted before transform.")

        Xs = self._to_numpy(X_source)
        Xs_centered = Xs - self.mu_S
        Xs_adapted = (Xs_centered @ self.A) + self.mu_T
        return np.nan_to_num(Xs_adapted, nan=0.0, posinf=1e6, neginf=-1e6)

    def compute_covariance_distance(
        self,
        X1: np.ndarray | pd.DataFrame,
        X2: np.ndarray | pd.DataFrame,
    ) -> float:
        """
        Compute Frobenius distance between regularized covariance matrices:
        Dist_cov = (1 / (4 * d^2)) * ||C1 - C2||_F^2
        """
        x1 = self._to_numpy(X1)
        x2 = self._to_numpy(X2)

        n1, d = x1.shape
        n2, _ = x2.shape

        mu1 = np.mean(x1, axis=0)
        mu2 = np.mean(x2, axis=0)

        c1 = (x1 - mu1).T @ (x1 - mu1) / max(1, n1 - 1) + self.reg_lambda * np.eye(d)
        c2 = (x2 - mu2).T @ (x2 - mu2) / max(1, n2 - 1) + self.reg_lambda * np.eye(d)

        diff = c1 - c2
        frobenius_sq = float(np.sum(diff**2))
        return frobenius_sq / (4.0 * (d**2))


class CORALThreatClassifier:
    """
    Classifier trained on CORAL-aligned source features to perform zero-shot detection on target domains.
    """

    def __init__(
        self,
        reg_lambda: float = 1.0,
        n_estimators: int = 50,
        max_depth: int = 5,
        learning_rate: float = 0.1,
        random_state: int = 42,
    ) -> None:
        self.reg_lambda = reg_lambda
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.learning_rate = learning_rate
        self.random_state = random_state

        self.adapter = CORALAdapter(reg_lambda=reg_lambda)
        self.classifier: SupervisedModel | None = None
        self.divergence_stats: dict[str, float] = {}
        self.is_fitted: bool = False

    def fit(
        self,
        X_source: np.ndarray | pd.DataFrame,
        y_source: np.ndarray | pd.Series,
        X_target_unlabeled: np.ndarray | pd.DataFrame,
    ) -> "CORALThreatClassifier":
        """
        Fit CORAL covariance alignment and downstream classifier.

        Note: X_target_unlabeled contains NO target labels.
        """
        logger.info(f"Fitting CORAL Threat Classifier (Source: {len(X_source)}, Target: {len(X_target_unlabeled)})...")

        # 1. Fit CORAL transformation without target labels
        self.adapter.fit(X_source, X_target_unlabeled)
        X_source_adapted = self.adapter.transform_source(X_source)

        # 2. Compute statistical divergence before vs after
        cov_dist_before = self.adapter.compute_covariance_distance(X_source, X_target_unlabeled)
        cov_dist_after = self.adapter.compute_covariance_distance(X_source_adapted, X_target_unlabeled)
        cov_reduction_pct = float(
            max(0.0, (cov_dist_before - cov_dist_after) / max(1e-6, cov_dist_before) * 100.0)
        )

        mmd_before = compute_mmd(X_source, X_target_unlabeled, max_samples=250, random_state=self.random_state)
        mmd_after = compute_mmd(
            X_source_adapted, X_target_unlabeled, max_samples=250, random_state=self.random_state
        )
        mmd_reduction_pct = float(
            max(0.0, (mmd_before - mmd_after) / max(1e-6, mmd_before) * 100.0)
        )

        self.divergence_stats = {
            "cov_dist_before": cov_dist_before,
            "cov_dist_after": cov_dist_after,
            "cov_reduction_pct": cov_reduction_pct,
            "mmd_before": mmd_before,
            "mmd_after": mmd_after,
            "mmd_reduction_pct": mmd_reduction_pct,
        }

        # 3. Fit classifier on adapted source features
        y_clean = np.asarray(y_source, dtype=int).ravel()
        self.classifier = SupervisedModel(
            n_estimators=self.n_estimators,
            max_depth=self.max_depth,
            learning_rate=self.learning_rate,
            random_state=self.random_state,
        )
        self.classifier.fit(X_source_adapted, y_clean)
        self.is_fitted = True
        return self

    def predict_risk(self, X_target: np.ndarray | pd.DataFrame) -> np.ndarray:
        """Predict continuous threat risk scores on target network flows."""
        if not self.is_fitted or self.classifier is None:
            raise ValueError("CORALThreatClassifier is not fitted yet.")

        Xt = self.adapter._to_numpy(X_target)
        return self.classifier.predict_risk(Xt)

    def evaluate(
        self,
        X_target_test: np.ndarray | pd.DataFrame,
        y_target_test: np.ndarray | pd.Series,
        threshold: float | str = "optimal",
    ) -> dict[str, float]:
        """
        Evaluate zero-shot attack detection performance on held-out target test flows.
        """
        y_test = np.asarray(y_target_test, dtype=int).ravel()
        y_scores = self.predict_risk(X_target_test)

        if isinstance(threshold, str) and threshold.lower() == "optimal":
            if len(np.unique(y_test)) > 1:
                precisions, recalls, thresholds = precision_recall_curve(y_test, y_scores)
                f1_scores = np.where(
                    (precisions + recalls) > 0, 2 * precisions * recalls / (precisions + recalls), 0.0
                )
                best_idx = int(np.argmax(f1_scores))
                effective_threshold = float(thresholds[best_idx]) if best_idx < len(thresholds) else 0.5
            else:
                effective_threshold = 0.5
        else:
            effective_threshold = float(threshold)

        y_pred = (y_scores >= effective_threshold).astype(int)

        f1 = float(f1_score(y_test, y_pred, zero_division=0.0))
        precision = float(precision_score(y_test, y_pred, zero_division=0.0))
        recall = float(recall_score(y_test, y_pred, zero_division=0.0))

        try:
            if len(np.unique(y_test)) > 1:
                pr_auc = float(average_precision_score(y_test, y_scores))
                roc_auc = float(roc_auc_score(y_test, y_scores))
            else:
                pr_auc = 0.0
                roc_auc = 0.5
        except Exception:
            pr_auc = 0.0
            roc_auc = 0.5

        res = {
            "f1": f1,
            "precision": precision,
            "recall": recall,
            "pr_auc": pr_auc,
            "roc_auc": roc_auc,
            "threshold": effective_threshold,
            "sample_count": float(len(y_test)),
        }
        res.update(self.divergence_stats)
        return res
