"""
Evasion Robustness Test.

Perturbs attack features toward the benign centroid to simulate evasion tactics,
and evaluates model robustness at different perturbation intensities.
"""

import logging
from pathlib import Path

import pandas as pd
import numpy as np
import joblib

from src.evaluation.metrics import evaluate_classification

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

def main():
    processed_dir = Path("data/processed")
    models_dir = Path("saved_models")
    eval_dir = Path("evaluation_results")
    eval_dir.mkdir(exist_ok=True)
    
    logger.info("Loading models and data for evasion test...")
    try:
        train_df = pd.read_parquet(processed_dir / "std_train.parquet")
        test_df = pd.read_parquet(processed_dir / "std_test.parquet")
        
        ueba = joblib.load(models_dir / "ueba_model.joblib")
        xgb = joblib.load(models_dir / "xgb_model.joblib")
        with open(models_dir / "fusion_model.pkl", "rb") as f:
            import pickle
            fuser = pickle.load(f)
    except Exception as e:
        logger.error(f"Failed to load required files: {e}")
        return
        
    exclude = {"Label", "is_attack", "MetricGroup"}
    feature_cols = [c for c in train_df.columns if c not in exclude]
    
    # 1. Compute Benign Centroid
    benign_train = train_df[train_df["Label"] == "Benign"]
    benign_centroid = benign_train[feature_cols].mean().values
    
    # 2. Extract attacks from test set
    attacks_test = test_df[test_df["is_attack"] == 1].copy()
    attacks_X_orig = attacks_test[feature_cols].values
    
    benign_test = test_df[test_df["is_attack"] == 0].copy()
    benign_X = benign_test[feature_cols].values
    
    perturbations = [0.0, 0.1, 0.2, 0.5]
    results = []
    
    logger.info("Running evasion test on Fused Model...")
    for alpha in perturbations:
        # Move attack features toward benign centroid
        # X_adv = (1 - alpha) * X_orig + alpha * centroid
        attacks_X_adv = (1 - alpha) * attacks_X_orig + alpha * benign_centroid
        
        # Recombine with benign test set
        X_test_adv = np.vstack([benign_X, attacks_X_adv])
        y_test_adv = np.concatenate([np.zeros(len(benign_X)), np.ones(len(attacks_X_adv))])
        
        # Predict
        ueba_probs = ueba.predict_risk(X_test_adv)
        xgb_probs = xgb.predict_risk(X_test_adv)
        fused_probs = fuser.fuse(ueba_probs, xgb_probs)
        fused_preds = (fused_probs >= 0.5).astype(int)
        
        mets = evaluate_classification(y_test_adv, fused_preds, fused_probs, title=f"Evasion alpha={alpha}")
        mets["Perturbation"] = f"{int(alpha * 100)}%"
        results.append(mets)
        
    res_df = pd.DataFrame(results).set_index("Perturbation")
    logger.info("\n" + res_df.to_string())
    res_df.to_csv(eval_dir / "evasion_results.csv")
    
if __name__ == "__main__":
    main()
