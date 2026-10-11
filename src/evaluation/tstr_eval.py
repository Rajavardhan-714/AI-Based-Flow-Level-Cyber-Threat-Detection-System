"""
TSTR (Train Synthetic, Test Real) Evaluation.

Compares model performance when trained on real data vs synthetic data.
"""

import logging
from pathlib import Path

import pandas as pd
import numpy as np

from src.models.supervised_model import SupervisedModel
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
    
    logger.info("Loading datasets for TSTR evaluation...")
    try:
        real_train = pd.read_parquet(processed_dir / "std_train.parquet")
        real_test = pd.read_parquet(processed_dir / "std_test.parquet")
    except Exception as e:
        logger.error(f"Failed to load real data: {e}")
        return
        
    synth_files = {
        "SMOTE": "smote_augmented.parquet",
        "CTGAN": "ctgan_augmented.parquet",
        "TVAE": "tvae_augmented.parquet"
    }
    
    real_train_X, real_train_y = get_arrays(real_train)
    test_X, test_y = get_arrays(real_test)
    
    results = []
    
    def run_eval(name: str, t_X, t_y):
        logger.info(f"--- TSTR: {name} ---")
        xgb = SupervisedModel(n_estimators=50, max_depth=4)
        xgb.fit(t_X, t_y)
        probs = xgb.predict_risk(test_X)
        preds = (probs >= 0.5).astype(int)
        mets = evaluate_classification(test_y, preds, probs, title=f"TSTR - {name}")
        mets["Training_Data"] = name
        results.append(mets)
        
    # TRTR (Train Real, Test Real)
    run_eval("Real", real_train_X, real_train_y)
    
    # TSTR (Train Synthetic, Test Real)
    for name, filename in synth_files.items():
        filepath = synth_dir / filename
        if not filepath.exists():
            logger.warning(f"{name} data not found at {filepath}. Skipping.")
            continue
            
        synth_df = pd.read_parquet(filepath)
        # We need a full training set for TSTR: Real Benign + Synthetic Attacks
        real_benign = real_train[real_train["Label"] == "Benign"]
        synth_attacks = synth_df[synth_df["Label"] != "Benign"]
        
        combined_train = pd.concat([real_benign, synth_attacks], ignore_index=True)
        s_X, s_y = get_arrays(combined_train)
        
        run_eval(name, s_X, s_y)
        
    res_df = pd.DataFrame(results).set_index("Training_Data")
    logger.info("\n" + res_df.to_string())
    res_df.to_csv(eval_dir / "tstr_results.csv")
    
if __name__ == "__main__":
    main()
