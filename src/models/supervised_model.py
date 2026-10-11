"""
Supervised Threat Model — XGBoost Classifier.

Predicts specific attacks based on network and behavioral features.
Outputs probability distributions over classes (or binary risk).

Usage:
    from src.models.supervised_model import SupervisedModel
    model = SupervisedModel()
    model.fit(X_train, y_train)
    probs = model.predict_proba(X_test)
"""

import logging
from typing import Any

import numpy as np
import pandas as pd
import xgboost as xgb

logger = logging.getLogger(__name__)


class SupervisedModel:
    """
    XGBoost-based supervised classifier for threat detection.
    """
    
    def __init__(
        self,
        n_estimators: int = 200,
        max_depth: int = 6,
        learning_rate: float = 0.05,
        random_state: int = 42,
    ):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.learning_rate = learning_rate
        self.random_state = random_state
        
        # We default to binary classification (0=benign, 1=attack)
        # For multi-class, we would use 'multi:softprob'
        self.model = xgb.XGBClassifier(
            n_estimators=n_estimators,
            max_depth=max_depth,
            learning_rate=learning_rate,
            random_state=random_state,
            objective="binary:logistic",
            eval_metric="auc",
            n_jobs=-1,
            use_label_encoder=False,
        )
        self.is_fitted = False
        self.feature_names_ = None

    def fit(
        self, 
        X: np.ndarray | pd.DataFrame, 
        y: np.ndarray | pd.Series,
        eval_set: list[tuple] | None = None,
    ) -> "SupervisedModel":
        """
        Fit the supervised classifier.
        """
        if isinstance(X, pd.DataFrame):
            self.feature_names_ = X.columns.tolist()
            
        logger.info(f"Fitting XGBoost Model on {len(X)} samples...")
        
        if eval_set:
            self.model.set_params(early_stopping_rounds=20)
            self.model.fit(
                X, y,
                eval_set=eval_set,
                verbose=False,
            )
            logger.info(f"  Best iteration: {self.model.best_iteration}")
        else:
            self.model.fit(X, y)
            
        self.is_fitted = True
        return self

    def predict_risk(self, X: np.ndarray | pd.DataFrame) -> np.ndarray:
        """
        Predict continuous threat risk scores [0, 1].
        This is the probability of the 'attack' class.
        """
        if not self.is_fitted:
            raise ValueError("Model is not fitted yet.")
        
        # predict_proba returns [P(class_0), P(class_1)]
        probs = self.model.predict_proba(X)
        return probs[:, 1]

    def predict(self, X: np.ndarray | pd.DataFrame) -> np.ndarray:
        """
        Predict binary labels (1 = attack, 0 = benign).
        """
        if not self.is_fitted:
            raise ValueError("Model is not fitted yet.")
        
        return self.model.predict(X)
        
    def get_feature_importances(self) -> dict[str, float]:
        """
        Get feature importance scores.
        """
        if not self.is_fitted:
            raise ValueError("Model is not fitted yet.")
            
        importances = self.model.feature_importances_
        if self.feature_names_ is not None:
            return {
                name: float(imp) 
                for name, imp in zip(self.feature_names_, importances)
            }
        else:
            return {f"feature_{i}": float(imp) for i, imp in enumerate(importances)}
