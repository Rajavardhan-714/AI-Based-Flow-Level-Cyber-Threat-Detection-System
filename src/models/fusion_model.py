"""
Fusion Logic — Combines predictions from multiple models.

Implements late fusion (score-level fusion) combining:
1. UEBA (Unsupervised anomaly score)
2. Supervised (XGBoost probability)
"""

import logging
import numpy as np

logger = logging.getLogger(__name__)


class RiskFuser:
    """
    Fuses risk scores from multiple base models into a single unified risk score.
    """
    
    def __init__(self, weights: dict[str, float] | None = None):
        if weights is None:
            self.weights = {"ueba": 0.3, "supervised": 0.7}
        else:
            total = sum(weights.values())
            self.weights = {k: v / total for k, v in weights.items()}
            
        logger.info(f"Initialized RiskFuser with weights: {self.weights}")

    def fuse(self, ueba_scores: np.ndarray, supervised_scores: np.ndarray) -> np.ndarray:
        w_ueba = self.weights.get("ueba", 0.0)
        w_sup = self.weights.get("supervised", 0.0)
        
        return (ueba_scores * w_ueba) + (supervised_scores * w_sup)
