"""
Ablation Studies — Flow-level Detection.

Runs experiments with/without synthetic data augmentation,
and evaluates Anomaly vs Supervised vs Fused performance.
"""

import logging
from pathlib import Path

import pandas as pd
import numpy as np

from src.models.ueba_model import UEBAModel
from src.models.supervised_model import SupervisedModel
from src.models.fusion_model import RiskFuser
from src.evaluation.metrics import evaluate_classification

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

def get_arrays(df):
    exclude = {"Label", "is_attack", "MetricGroup"}
    feature_cols = [c for c in df.columns if c not in exclude]
    X = df[feature_cols].values
    y = df["is_attack"].values if "is_attack" in df.columns else np.zeros(len(df))
    return X, y

def main():
    processed_dir = Path("data/processed")
    synth_dir = Path("data/synthetic")
    eval_dir = Path("evaluation_results")
    eval_dir.mkdir(exist_ok=True)
    
    logger.info("Loading splits for ablation...")
    try:
        train_df = pd.read_parquet(processed_dir / "std_train.parquet")
        val_df = pd.read_parquet(processed_dir / "std_val.parquet")
        test_df = pd.read_parquet(processed_dir / "std_test.parquet")
    except Exception as e:
        logger.error(f"Failed to load standard splits: {e}")
        return
        
    try:
        smote_df = pd.read_parquet(synth_dir / "smote_augmented.parquet")
        train_augmented_df = pd.concat([train_df, smote_df[smote_df["Label"] != "Benign"]], ignore_index=True)
    except Exception:
        train_augmented_df = train_df
        logger.warning("No SMOTE data found. Ablation on augmentation will compare identical sets.")
        
    val_X, val_y = get_arrays(val_df)
    test_X, test_y = get_arrays(test_df)
    
    results = []
    
    def run_eval(name: str, t_df: pd.DataFrame):
        logger.info(f"--- Ablation: {name} ---")
        t_X, t_y = get_arrays(t_df)
        
        # UEBA
        benign_df = t_df[t_df["Label"] == "Benign"]
        b_X, _ = get_arrays(benign_df)
        ueba = UEBAModel(contamination=0.01, n_estimators=100)
        ueba.fit(b_X)
        ueba_probs = ueba.predict_risk(test_X)
        r_ueba = evaluate_classification(test_y, (ueba_probs >= 0.5).astype(int), ueba_probs, title=f"{name} - UEBA")
        r_ueba["Configuration"] = f"{name} - UEBA"
        results.append(r_ueba)
        
        # Supervised
        xgb = SupervisedModel(n_estimators=50, max_depth=4) # Smaller model for speed
        xgb.fit(t_X, t_y, eval_set=[(val_X, val_y)])
        xgb_probs = xgb.predict_risk(test_X)
        r_xgb = evaluate_classification(test_y, (xgb_probs >= 0.5).astype(int), xgb_probs, title=f"{name} - Supervised")
        r_xgb["Configuration"] = f"{name} - Supervised"
        results.append(r_xgb)
        
        # Fused
        fuser = RiskFuser(weights={"ueba": 0.3, "supervised": 0.7})
        fused_probs = fuser.fuse(ueba_probs, xgb_probs)
        r_fused = evaluate_classification(test_y, (fused_probs >= 0.5).astype(int), fused_probs, title=f"{name} - Fused")
        r_fused["Configuration"] = f"{name} - Fused"
        results.append(r_fused)
        
    run_eval("Real-Only", train_df)
    run_eval("Augmented", train_augmented_df)
    
    res_df = pd.DataFrame(results)
    res_df = res_df.set_index("Configuration")
    logger.info("\n" + res_df.to_string())
    res_df.to_csv(eval_dir / "ablation_results.csv")
    
if __name__ == "__main__":
    main()
