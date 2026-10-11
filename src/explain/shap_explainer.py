"""
Explainability Module — SHAP values for XGBoost Model.

Provides local and global feature attributions for risk scores.

Usage:
    from src.explain.shap_explainer import RiskExplainer
    explainer = RiskExplainer(model)
    local_explanation = explainer.explain_instance(X_instance)
"""

import logging

import numpy as np
import pandas as pd
import shap
import matplotlib.pyplot as plt

logger = logging.getLogger(__name__)


class RiskExplainer:
    """
    SHAP-based explainer for the XGBoost Supervised Model.
    """
    
    def __init__(self, model, feature_names: list[str] | None = None):
        """
        Parameters
        ----------
        model : SupervisedModel
            Trained SupervisedModel wrapper containing the XGBClassifier.
        feature_names : list[str], optional
            Names of the features.
        """
        self.model_wrapper = model
        self.xgb_model = model.model
        self.feature_names = feature_names or model.feature_names_
        
        # Use TreeExplainer for XGBoost
        self.explainer = shap.TreeExplainer(self.xgb_model)
        logger.info("Initialized SHAP TreeExplainer.")

    def explain_instance(
        self, 
        X_instance: np.ndarray | pd.DataFrame,
        top_k: int = 5
    ) -> dict:
        """
        Explain a single instance or small batch of instances.
        
        Returns the top_k features contributing to the anomaly/risk score.
        """
        if isinstance(X_instance, pd.DataFrame):
            X_val = X_instance.values
        else:
            X_val = X_instance
            
        # Ensure 2D
        if X_val.ndim == 1:
            X_val = X_val.reshape(1, -1)
            
        shap_values = self.explainer.shap_values(X_val)
        
        # Depending on objective, shap_values might be a list (multiclass) or array
        if isinstance(shap_values, list):
            # Binary classification usually has shap_values[1] for positive class
            shap_values = shap_values[1]
            
        explanations = []
        for i in range(len(X_val)):
            # Get SHAP values for this instance
            sv = shap_values[i]
            
            # Sort by absolute SHAP value
            top_indices = np.argsort(np.abs(sv))[::-1][:top_k]
            
            exp = {}
            for idx in top_indices:
                feat_name = self.feature_names[idx] if self.feature_names else f"Feature_{idx}"
                exp[feat_name] = float(sv[idx])
                
            explanations.append(exp)
            
        if len(explanations) == 1:
            return explanations[0]
        return explanations

    def summary_plot(self, X_background: np.ndarray | pd.DataFrame, save_path: str | None = None):
        """
        Generate and save a SHAP summary plot.
        """
        shap_values = self.explainer.shap_values(X_background)
        if isinstance(shap_values, list):
            shap_values = shap_values[1]
            
        if isinstance(X_background, pd.DataFrame):
            features = X_background
        else:
            features = pd.DataFrame(
                X_background, 
                columns=self.feature_names or [f"F_{i}" for i in range(X_background.shape[1])]
            )
            
        plt.figure(figsize=(10, 8))
        shap.summary_plot(shap_values, features, show=False)
        
        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches="tight")
            logger.info(f"Saved SHAP summary plot to {save_path}")
        else:
            plt.show()
        plt.close()
