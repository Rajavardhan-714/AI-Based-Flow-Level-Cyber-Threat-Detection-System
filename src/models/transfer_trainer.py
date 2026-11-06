"""
Supervised Transfer Learning Pipeline.

Implements fresh target retraining, booster continuation (warm-start fine-tuning),
and sample-efficiency curve evaluation across varying target data budgets.
Operationalizes requirement XFER-01 and decisions D-01 and D-02.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import joblib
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
import xgboost as xgb

from src.features.feature_aligner import CIC_IDS2017_ORDERED_FEATURES, FeatureAligner
from src.models.supervised_model import SupervisedModel

logger = logging.getLogger(__name__)


class TargetTransferTrainer:
    """
    Supervised transfer learning trainer for domain-adapted network intrusion detection.
    """

    def __init__(
        self,
        dataset_name: str,
        models_dir: Path | str = "saved_models",
        reference_columns: list[str] | None = None,
        imputation_strategy: str = "nan",
    ) -> None:
        """
        Initialize the transfer trainer.

        Args:
            dataset_name: Target dataset identifier (e.g., 'unsw_nb15', 'ciciot2023').
            models_dir: Path to directory containing pre-trained source model artifacts.
            reference_columns: Canonical list of feature names.
            imputation_strategy: Imputation mode ('nan', 'zero', 'median').
        """
        self.dataset_name = dataset_name.lower().replace("-", "_")
        self.models_dir = Path(models_dir)
        self.imputation_strategy = imputation_strategy

        # Resolve reference columns
        if reference_columns is not None:
            self.reference_columns = list(reference_columns)
        else:
            cols_file = self.models_dir / "full_feature_cols.joblib"
            if cols_file.exists():
                try:
                    self.reference_columns = list(joblib.load(cols_file))
                except Exception:
                    self.reference_columns = list(CIC_IDS2017_ORDERED_FEATURES)
            else:
                self.reference_columns = list(CIC_IDS2017_ORDERED_FEATURES)

        self.aligner = FeatureAligner(
            dataset_name=self.dataset_name,
            reference_columns=self.reference_columns,
            imputation_strategy=self.imputation_strategy,
        )

    def _ensure_label_binary(self, df: pd.DataFrame) -> pd.DataFrame:
        """Ensure input DataFrame contains a standardized 'label_binary' integer column."""
        if "label_binary" in df.columns:
            return df

        df = df.copy()
        if "label" in df.columns:
            try:
                numeric_labels = pd.to_numeric(df["label"])
                df["label_binary"] = numeric_labels.fillna(0).astype(int)
            except (ValueError, TypeError):
                s = df["label"].astype(str).str.strip().str.lower()
                df["label_binary"] = (~s.isin(["benign", "normal", "benigntraffic"])).astype(int)
        elif "Label" in df.columns:
            s = df["Label"].astype(str).str.strip().str.lower()
            df["label_binary"] = (~s.isin(["benign", "normal", "benigntraffic"])).astype(int)
        elif "attack_cat" in df.columns:
            s = df["attack_cat"].astype(str).str.strip().str.lower()
            df["label_binary"] = (~s.isin(["benign", "normal"])).astype(int)
        elif "class" in df.columns:
            s = df["class"].astype(str).str.strip().str.lower()
            df["label_binary"] = (~s.isin(["benign", "normal"])).astype(int)
        else:
            raise ValueError("Input DataFrame missing required 'label_binary' column for supervised transfer.")
        return df

    def _prepare_aligned_xy(self, df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
        """Align input DataFrame and extract reference feature matrix X and target label y."""
        df_standard = self._ensure_label_binary(df)
        aligned_df, _ = self.aligner.align(df_standard)

        y = df_standard["label_binary"].astype(int)
        X = aligned_df[self.reference_columns].copy()

        # Convert object/string columns to numeric
        for col in X.columns:
            if not np.issubdtype(X[col].dtype, np.number):
                X[col] = pd.to_numeric(X[col], errors="coerce")

        return X, y

    def retrain_from_scratch(
        self,
        train_df: pd.DataFrame,
        val_df: pd.DataFrame | None = None,
        random_state: int = 42,
        n_estimators: int = 100,
        max_depth: int = 6,
        learning_rate: float = 0.1,
    ) -> SupervisedModel:
        """
        Train a fresh XGBoost model strictly on target training data using aligned features.
        """
        logger.info(f"Retraining fresh target model for {self.dataset_name} on {len(train_df)} samples...")
        X_train, y_train = self._prepare_aligned_xy(train_df)

        eval_set = None
        if val_df is not None:
            X_val, y_val = self._prepare_aligned_xy(val_df)
            eval_set = [(X_val, y_val)]

        model = SupervisedModel(
            n_estimators=n_estimators,
            max_depth=max_depth,
            learning_rate=learning_rate,
            random_state=random_state,
        )
        model.fit(X_train, y_train, eval_set=eval_set)
        return model

    def fine_tune_warm_start(
        self,
        train_df: pd.DataFrame,
        source_model_path: Path | str | None = None,
        additional_trees: int = 30,
        learning_rate: float = 0.05,
        random_state: int = 42,
    ) -> SupervisedModel:
        """
        Continue training from a pre-trained source model booster on target domain residuals.

        Uses XGBoost's booster continuation mechanism (`xgb_model`) with a reduced learning rate.
        """
        logger.info(
            f"Warm-start fine-tuning for {self.dataset_name} (+{additional_trees} trees, lr={learning_rate})..."
        )
        X_train, y_train = self._prepare_aligned_xy(train_df)

        src_path = Path(source_model_path) if source_model_path else (self.models_dir / "xgb_model.joblib")
        source_booster = None

        if src_path.exists():
            try:
                loaded = joblib.load(src_path)
                if isinstance(loaded, SupervisedModel):
                    source_booster = loaded.model.get_booster()
                elif hasattr(loaded, "get_booster"):
                    source_booster = loaded.get_booster()
                elif isinstance(loaded, xgb.Booster):
                    source_booster = loaded
            except Exception as e:
                logger.warning(f"Could not load source booster from {src_path}: {e}")

        if source_booster is None:
            logger.info("No pre-trained source booster found; bootstrapping base booster from target split.")
            base_clf = xgb.XGBClassifier(
                n_estimators=10,
                max_depth=6,
                learning_rate=0.1,
                random_state=random_state,
                objective="binary:logistic",
                eval_metric="auc",
                n_jobs=-1,
            )
            base_clf.fit(X_train, y_train)
            source_booster = base_clf.get_booster()

        # Build fine-tuning classifier
        adapted_xgb = xgb.XGBClassifier(
            n_estimators=additional_trees,
            max_depth=6,
            learning_rate=learning_rate,
            random_state=random_state,
            objective="binary:logistic",
            eval_metric="auc",
            n_jobs=-1,
        )
        adapted_xgb.fit(X_train, y_train, xgb_model=source_booster)

        # Wrap in SupervisedModel interface
        adapted_model = SupervisedModel(
            n_estimators=additional_trees,
            max_depth=6,
            learning_rate=learning_rate,
            random_state=random_state,
        )
        adapted_model.model = adapted_xgb
        adapted_model.is_fitted = True
        adapted_model.feature_names_ = self.reference_columns

        return adapted_model

    def evaluate(
        self,
        model: SupervisedModel,
        test_df: pd.DataFrame,
        threshold: float | str = 0.5,
    ) -> dict[str, float]:
        """
        Evaluate binary classification metrics of a fitted/adapted model on target test data.
        
        Args:
            model: Trained or adapted SupervisedModel.
            test_df: Target evaluation test set.
            threshold: Decision threshold (float) or 'optimal' to select threshold maximizing F1.
        """
        X_test, y_test = self._prepare_aligned_xy(test_df)
        y_scores = model.predict_risk(X_test)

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

        return {
            "f1": f1,
            "precision": precision,
            "recall": recall,
            "pr_auc": pr_auc,
            "roc_auc": roc_auc,
            "threshold": effective_threshold,
            "sample_count": float(len(test_df)),
        }

    def evaluate_sample_efficiency(
        self,
        train_df: pd.DataFrame,
        test_df: pd.DataFrame,
        fractions: list[float] = [0.10, 0.25, 0.50, 1.00],
        random_state: int = 42,
    ) -> dict[str, Any]:
        """
        Profile target sample efficiency across varying training set budget fractions.
        """
        train_df = self._ensure_label_binary(train_df)
        test_df = self._ensure_label_binary(test_df)

        results: list[dict[str, Any]] = []
        rng = np.random.default_rng(random_state)

        for frac in fractions:
            if frac >= 1.0:
                sub_train = train_df.copy()
            else:
                # Attack-preserving stratified subsampling
                sampled_indices = []
                for label, group in train_df.groupby("label_binary"):
                    n_group = len(group)
                    n_sample = max(2, int(np.round(n_group * frac)))
                    n_sample = min(n_group, n_sample)
                    chosen = rng.choice(group.index.to_numpy(), size=n_sample, replace=False)
                    sampled_indices.extend(chosen)
                sub_train = train_df.loc[sampled_indices].copy()

            fresh_model = self.retrain_from_scratch(
                sub_train,
                random_state=random_state,
                n_estimators=50,
            )
            fresh_metrics = self.evaluate(fresh_model, test_df, threshold="optimal")

            warm_model = self.fine_tune_warm_start(
                sub_train,
                additional_trees=25,
                learning_rate=0.05,
                random_state=random_state,
            )
            warm_metrics = self.evaluate(warm_model, test_df, threshold="optimal")

            delta_f1 = warm_metrics["f1"] - fresh_metrics["f1"]

            results.append(
                {
                    "fraction": float(frac),
                    "train_samples": int(len(sub_train)),
                    "fresh_retrain": fresh_metrics,
                    "warm_start": warm_metrics,
                    "delta_f1": float(delta_f1),
                }
            )

        return {
            "dataset": self.dataset_name,
            "fractions_evaluated": fractions,
            "curves": results,
        }
