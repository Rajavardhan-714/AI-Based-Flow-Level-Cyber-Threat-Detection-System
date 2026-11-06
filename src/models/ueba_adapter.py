"""
Unsupervised UEBA Benign Adaptation and Empirical Quantile Risk Re-Calibration.

Adapts behavioral anomaly baselines exclusively to benign flows from target network domains
using the Phase 6 canonical feature alignment.
Operationalizes requirement XFER-02 and decision D-03.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)

from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES, FeatureAligner

logger = logging.getLogger(__name__)


class TargetUEBAAdapter:
    """
    Unsupervised Entity Behavior Analytics adapter for target networks.
    """

    def __init__(
        self,
        dataset_name: str,
        contamination: float = 0.02,
        n_estimators: int = 100,
        random_state: int = 42,
        reference_columns: list[str] | None = None,
    ) -> None:
        """
        Initialize the UEBA adapter.

        Args:
            dataset_name: Target dataset identifier (e.g. 'unsw_nb15', 'cic_ids2018').
            contamination: Expected anomaly fraction in baseline (strictly benign, default 0.02).
            n_estimators: Number of isolation trees in the ensemble.
            random_state: Random seed for reproducibility.
            reference_columns: Canonical list of feature names.
        """
        self.dataset_name = dataset_name.lower().replace("-", "_")
        self.contamination = contamination
        self.n_estimators = n_estimators
        self.random_state = random_state
        self.reference_columns = (
            list(reference_columns) if reference_columns is not None else list(CIC_IDS2017_ORDERED_FEATURES)
        )

        self.aligner = FeatureAligner(
            dataset_name=self.dataset_name,
            reference_columns=self.reference_columns,
            imputation_strategy="median",
        )
        self.feature_medians: dict[str, float] = {}
        self.calibration_percentiles: dict[str, float] = {}
        self.model: IsolationForest | None = None
        self.is_fitted: bool = False

    def _ensure_label_binary(self, df: pd.DataFrame) -> pd.DataFrame:
        """Ensure input DataFrame has a standardized 'label_binary' column."""
        if "label_binary" in df.columns:
            return df

        df_copy = df.copy()
        if "label" in df_copy.columns:
            try:
                numeric_labels = pd.to_numeric(df_copy["label"])
                df_copy["label_binary"] = numeric_labels.fillna(0).astype(int)
            except (ValueError, TypeError):
                s = df_copy["label"].astype(str).str.strip().str.lower()
                df_copy["label_binary"] = (~s.isin(["benign", "normal", "benigntraffic"])).astype(int)
        elif "Label" in df_copy.columns:
            s = df_copy["Label"].astype(str).str.strip().str.lower()
            df_copy["label_binary"] = (~s.isin(["benign", "normal", "benigntraffic"])).astype(int)
        elif "attack_cat" in df_copy.columns:
            s = df_copy["attack_cat"].astype(str).str.strip().str.lower()
            df_copy["label_binary"] = (~s.isin(["benign", "normal"])).astype(int)
        elif "class" in df_copy.columns:
            s = df_copy["class"].astype(str).str.strip().str.lower()
            df_copy["label_binary"] = (~s.isin(["benign", "normal"])).astype(int)
        else:
            raise ValueError(
                f"DataFrame for {self.dataset_name} has no recognized label column to identify benign traffic."
            )
        return df_copy

    def extract_benign_flows(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Strictly extract benign network flows (label_binary == 0).

        Raises ValueError if no benign flows are present.
        """
        df_copy = self._ensure_label_binary(df)
        benign_df = df_copy[df_copy["label_binary"] == 0].copy()
        if len(benign_df) == 0:
            raise ValueError(f"No benign flows found in target training split for {self.dataset_name}.")

        return benign_df

    def _prepare_matrix(self, df: pd.DataFrame, is_fitting: bool = False) -> np.ndarray:
        """Align input DataFrame and impute missing dimensions using target medians."""
        aligned_df, _ = self.aligner.align(df)
        X = aligned_df[self.reference_columns].copy()

        # Convert all columns to numeric
        for col in X.columns:
            if not np.issubdtype(X[col].dtype, np.number):
                X[col] = pd.to_numeric(X[col], errors="coerce")

        if is_fitting:
            # Compute empirical feature medians on target benign baseline
            self.feature_medians = {}
            for col in X.columns:
                med = X[col].median(skipna=True)
                self.feature_medians[col] = float(med) if not pd.isna(med) else 0.0

        # Impute missing values using fitted medians
        for col in X.columns:
            fallback = self.feature_medians.get(col, 0.0)
            X[col] = X[col].fillna(fallback)

        return np.nan_to_num(X.to_numpy(dtype=np.float32), nan=0.0, posinf=1e6, neginf=-1e6)

    def fit_target_baseline(self, train_df: pd.DataFrame) -> "TargetUEBAAdapter":
        """
        Fit domain-specific Isolation Forest baseline strictly on uncorrupted benign flows.
        """
        benign_df = self.extract_benign_flows(train_df)
        logger.info(
            f"Fitting Target UEBA Adapter for {self.dataset_name} on {len(benign_df)} benign samples..."
        )

        X_benign = self._prepare_matrix(benign_df, is_fitting=True)

        self.model = IsolationForest(
            n_estimators=self.n_estimators,
            contamination=self.contamination,
            random_state=self.random_state,
            n_jobs=-1,
        )
        self.model.fit(X_benign)

        # Invert decision function: positive values represent higher anomaly risk
        raw_benign = -self.model.decision_function(X_benign)

        # Record empirical quantile calibration thresholds
        p50 = float(np.percentile(raw_benign, 50))
        p90 = float(np.percentile(raw_benign, 90))
        p95 = float(np.percentile(raw_benign, 95))
        p99 = float(np.percentile(raw_benign, 99))
        self.calibration_percentiles = {
            "p50": p50,
            "p90": p90,
            "p95": p95,
            "p99": p99,
            "scale": max(1e-4, p99 - p50),
        }

        self.is_fitted = True
        return self

    def calibrate_risk(self, raw_scores: np.ndarray) -> np.ndarray:
        """
        Map raw decision scores to calibrated continuous anomaly risk probabilities [0, 1].

        Anchored such that median benign flows receive risk < 0.2, 90th percentile ≈ 0.5,
        and extreme outliers receive risk > 0.8.
        """
        if not self.calibration_percentiles:
            # Fallback sigmoid
            return 1.0 / (1.0 + np.exp(-raw_scores * 5.0))

        p90 = self.calibration_percentiles["p90"]
        scale = self.calibration_percentiles["scale"]

        z = (raw_scores - p90) / scale
        risk_scores = 1.0 / (1.0 + np.exp(-2.5 * z))
        return np.clip(risk_scores, 0.0, 1.0)

    def predict_risk(self, df_or_X: pd.DataFrame | np.ndarray) -> np.ndarray:
        """
        Predict continuous anomaly risk scores in [0.0, 1.0].
        """
        if not self.is_fitted or self.model is None:
            raise ValueError("TargetUEBAAdapter is not fitted yet.")

        if isinstance(df_or_X, pd.DataFrame):
            X = self._prepare_matrix(df_or_X, is_fitting=False)
        else:
            X = np.nan_to_num(df_or_X, nan=0.0, posinf=1e6, neginf=-1e6)

        raw_scores = -self.model.decision_function(X)
        return self.calibrate_risk(raw_scores)

    def predict_anomaly(self, df_or_X: pd.DataFrame | np.ndarray, threshold: float = 0.5) -> np.ndarray:
        """
        Predict binary anomaly flags (1 = anomaly, 0 = normal) based on calibrated risk.
        """
        scores = self.predict_risk(df_or_X)
        return (scores >= threshold).astype(int)

    def evaluate(self, test_df: pd.DataFrame, threshold: float | str = "optimal") -> dict[str, float]:
        """
        Evaluate adapted UEBA model on a test split containing benign and attack flows.
        """
        test_df_copy = self._ensure_label_binary(test_df)
        y_test = test_df_copy["label_binary"].to_numpy().astype(int)
        y_scores = self.predict_risk(test_df_copy)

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
                roc_auc = float(roc_auc_score(y_test, y_scores))
                pr_auc = float(average_precision_score(y_test, y_scores))
            else:
                roc_auc = 0.5
                pr_auc = 0.0
        except Exception:
            roc_auc = 0.5
            pr_auc = 0.0

        # Benign False Alarm Rate (FPR on benign subset)
        benign_mask = y_test == 0
        if np.sum(benign_mask) > 0:
            far = float(np.mean(y_pred[benign_mask] == 1))
        else:
            far = 0.0

        return {
            "f1": f1,
            "precision": precision,
            "recall": recall,
            "roc_auc": roc_auc,
            "pr_auc": pr_auc,
            "threshold": effective_threshold,
            "false_alarm_rate": far,
            "sample_count": float(len(test_df)),
        }
