"""
Metrics & Evaluation — Flow-level detection metrics.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.metrics import (
    precision_score, recall_score, f1_score,
    confusion_matrix, precision_recall_curve, auc
)

logger = logging.getLogger(__name__)


def evaluate_classification(
    y_true: np.ndarray, 
    y_pred: np.ndarray, 
    y_prob: np.ndarray | None = None,
    groups: np.ndarray | None = None,
    title: str = "Model Evaluation",
    save_path: Path | None = None,
) -> dict:
    """
    Calculate detection metrics.
    Focuses on Precision, Recall, F1, PR-AUC, FPR, and per-class recall.
    """
    metrics = {}
    
    # Global metrics
    metrics["Precision"] = float(precision_score(y_true, y_pred, zero_division=0))
    metrics["Recall"] = float(recall_score(y_true, y_pred, zero_division=0))
    metrics["F1"] = float(f1_score(y_true, y_pred, zero_division=0))
    
    # FPR
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred).ravel()
    metrics["FPR"] = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
    
    # PR-AUC
    if y_prob is not None:
        precision_curve, recall_curve, _ = precision_recall_curve(y_true, y_prob)
        metrics["PR-AUC"] = float(auc(recall_curve, precision_curve))
    else:
        metrics["PR-AUC"] = 0.0
        
    # Per-group recall
    if groups is not None:
        df = pd.DataFrame({"true": y_true, "pred": y_pred, "group": groups})
        for grp, grp_df in df.groupby("group"):
            if grp_df["true"].sum() > 0: # Only attacks
                grp_tp = (grp_df["pred"] == 1).sum()
                metrics[f"Recall_{grp}"] = float(grp_tp / len(grp_df))
                
    logger.info(f"--- {title} Metrics ---")
    for k, v in metrics.items():
        logger.info(f"  {k}: {v:.4f}")
        
    return metrics


def summarize_seeds(results_list: list[dict]) -> pd.DataFrame:
    """Summarize a list of metric dictionaries into Mean ± Std."""
    df = pd.DataFrame(results_list)
    summary = pd.DataFrame({
        "Mean": df.mean(),
        "Std": df.std()
    })
    return summary
