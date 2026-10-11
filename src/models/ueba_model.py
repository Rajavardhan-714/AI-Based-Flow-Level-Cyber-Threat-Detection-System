"""
UEBA Model — Unsupervised Anomaly Detection.

Learns a behavioral baseline per entity using Isolation Forest.
Outputs an anomaly score (risk score) for new behavioral windows.

Usage:
    from src.models.ueba_model import UEBAModel
    model = UEBAModel()
    model.fit(X_train)
    scores = model.predict_risk(X_test)
"""

import logging
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

logger = logging.getLogger(__name__)


class UEBAModel:
    """
    Unsupervised Entity Behavior Analytics (UEBA) Model.
    
    Uses Isolation Forest to detect anomalous feature vectors.
    """
    
    def __init__(
        self,
        contamination: float = 0.05,
        n_estimators: int = 100,
        random_state: int = 42,
    ):
        self.contamination = contamination
        self.n_estimators = n_estimators
        self.random_state = random_state
        self.model = IsolationForest(
            n_estimators=n_estimators,
            contamination=contamination,
            random_state=random_state,
            n_jobs=-1,
        )
        self.is_fitted = False

    def fit(self, X: np.ndarray | pd.DataFrame, y: Any = None) -> "UEBAModel":
        """
        Fit the UEBA baseline.
        
        Note: While y is accepted for pipeline compatibility, it is ignored
        because this is an unsupervised model. In practice, you might want to
        fit only on the BENIGN (y=0) subset.
        """
        logger.info(f"Fitting UEBA Model (IsolationForest) on {len(X)} samples...")
        self.model.fit(X)
        self.is_fitted = True
        return self

    def predict_risk(self, X: np.ndarray | pd.DataFrame) -> np.ndarray:
        """
        Predict continuous anomaly risk scores [0, 1].
        
        Higher score = more anomalous (higher risk).
        """
        if not self.is_fitted:
            raise ValueError("Model is not fitted yet.")
            
        # decision_function returns negative for anomalies, positive for normal
        # We invert it so positive = anomaly (risk)
        raw_scores = -self.model.decision_function(X)
        
        # Min-max scale to roughly [0, 1] based on theoretical bounds or empirical
        # Instead of strict scaling, we can use a sigmoid or robust scaler.
        # Here we use a robust sigmoid-like mapping centered around 0.
        risk_scores = 1.0 / (1.0 + np.exp(-raw_scores * 5.0))
        
        return risk_scores

    def predict(self, X: np.ndarray | pd.DataFrame) -> np.ndarray:
        """
        Predict binary labels (1 = anomaly, 0 = normal).
        """
        if not self.is_fitted:
            raise ValueError("Model is not fitted yet.")
        
        # IsolationForest returns 1 for inliers, -1 for outliers.
        # We convert to 0 for inliers (normal), 1 for outliers (anomaly).
        preds = self.model.predict(X)
        return (preds == -1).astype(int)
