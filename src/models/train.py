"""
Training Pipeline — Flow-level Detection (5-seed evaluation).
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd
import joblib

from src.models.ueba_model import UEBAModel
from src.models.supervised_model import SupervisedModel
from src.models.fusion_model import RiskFuser
from src.evaluation.metrics import evaluate_classification, summarize_seeds
from sklearn.metrics import f1_score

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

def get_tabular_arrays(df: pd.DataFrame, label_col: str = "is_attack"):
    exclude = {"Label", "is_attack", "MetricGroup"}
    feature_cols = [c for c in df.columns if c not in exclude]
    
    X = df[feature_cols].values
    y = df[label_col].values if label_col in df.columns else np.zeros(len(df))
    groups = df["MetricGroup"].values if "MetricGroup" in df.columns else None
    return X, y, groups, feature_cols


def main():
    processed_dir = Path("data/processed")
    synth_dir = Path("data/synthetic")
    eval_dir = Path("evaluation_results")
    eval_dir.mkdir(exist_ok=True)
    
    logger.info("Loading split data...")
    try:
        train_df = pd.read_parquet(processed_dir / "std_train.parquet")
        val_df = pd.read_parquet(processed_dir / "std_val.parquet")
        test_df = pd.read_parquet(processed_dir / "std_test.parquet")
    except Exception as e:
        logger.error(f"Failed to load standard splits: {e}")
        return
        
    # Load synthetic data for TSTR / Augmentation ablation if available.
    # `rare_interpolated.parquet` holds the ultra-rare classes that bypass CTGAN/TVAE.
    synthetic_frames: list[pd.DataFrame] = []
    for name in ("smote_augmented.parquet", "rare_interpolated.parquet"):
        path = synth_dir / name
        if not path.exists():
            continue
        try:
            frame = pd.read_parquet(path)
        except Exception as exc:
            logger.warning("Could not read %s: %s", name, exc)
            continue
        if "Label" in frame.columns:
            frame = frame[frame["Label"] != "Benign"]
        if not frame.empty:
            synthetic_frames.append(frame)

    if synthetic_frames:
        train_augmented_df = pd.concat([train_df, *synthetic_frames], ignore_index=True)
    else:
        train_augmented_df = train_df
        logger.warning("SMOTE synthetic data not found. Running without augmentation.")

    val_X, val_y, _, _ = get_tabular_arrays(val_df)
    test_X, test_y, test_groups, feature_cols = get_tabular_arrays(test_df)
    
    import sys
    seeds = [int(s) for s in sys.argv[1:]] if len(sys.argv) > 1 else [42, 100, 2024, 777, 1234]
    
    results = {
        "ueba": [],
        "supervised": [],
        "fused": []
    }
    
    best_fused_f1 = 0
    
    for seed in seeds:
        logger.info(f"\n{'='*50}\nRunning Seed {seed}\n{'='*50}")
        
        # 1. Train UEBA Baseline (on real Benign only)
        logger.info("Training UEBA Baseline (Isolation Forest)...")
        benign_df = train_df[train_df["Label"] == "Benign"]
        b_X, _, _, _ = get_tabular_arrays(benign_df)
        
        ueba = UEBAModel(contamination=0.01, n_estimators=100, random_state=seed)
        ueba.fit(b_X)
        
        ueba_probs = ueba.predict_risk(test_X)
        ueba_preds = ueba.predict(test_X)
        
        r_ueba = evaluate_classification(test_y, ueba_preds, ueba_probs, test_groups, title=f"UEBA (Seed {seed})")
        results["ueba"].append(r_ueba)
        
        # 2. Train Supervised XGBoost (on Augmented)
        logger.info("Training Supervised XGBoost (Augmented)...")
        train_X, train_y, _, _ = get_tabular_arrays(train_augmented_df)
        
        xgb = SupervisedModel(n_estimators=150, max_depth=6, random_state=seed)
        xgb.fit(train_X, train_y, eval_set=[(val_X, val_y)])
        
        xgb_probs = xgb.predict_risk(test_X)
        xgb_preds = xgb.predict(test_X)
        
        r_xgb = evaluate_classification(test_y, xgb_preds, xgb_probs, test_groups, title=f"Supervised (Seed {seed})")
        results["supervised"].append(r_xgb)
        
        # 3. Fusion
        logger.info("Fusing models (Weights tuned on Val - static for now)...")
        # Grid search over validation set to find best fusion weights
        best_w = 0.5
        best_val_f1 = 0
        val_ueba_probs = ueba.predict_risk(val_X)
        val_xgb_probs = xgb.predict_risk(val_X)
        
        for w in np.linspace(0, 1.0, 11):
            fuser = RiskFuser(weights={"ueba": w, "supervised": 1 - w})
            fused_val_probs = fuser.fuse(val_ueba_probs, val_xgb_probs)
            val_f1 = f1_score(val_y, (fused_val_probs >= 0.5).astype(int), zero_division=0)
            if val_f1 > best_val_f1:
                best_val_f1 = val_f1
                best_w = w
                
        fuser = RiskFuser(weights={"ueba": best_w, "supervised": 1 - best_w})
        fused_probs = fuser.fuse(ueba_probs, xgb_probs)
        fused_preds = (fused_probs >= 0.5).astype(int)
        
        r_fused = evaluate_classification(test_y, fused_preds, fused_probs, test_groups, title=f"Fused (Seed {seed})")
        results["fused"].append(r_fused)
        
        # Save best model
        if r_fused["F1"] > best_fused_f1:
            best_fused_f1 = r_fused["F1"]
            Path("saved_models").mkdir(exist_ok=True)
            joblib.dump(ueba, "saved_models/ueba_model.joblib")
            joblib.dump(xgb, "saved_models/xgb_model.joblib")
            
            # Need to attach feature names for SHAP
            xgb.feature_names_ = feature_cols
            joblib.dump(xgb, "saved_models/xgb_model.joblib")
            
            import pickle
            with open("saved_models/fusion_model.pkl", "wb") as f:
                pickle.dump(fuser, f)
                
    # ─── Summarize Results ───
    logger.info(f"\n{'='*50}\n5-Seed Summary\n{'='*50}")
    summary_ueba = summarize_seeds(results["ueba"])
    summary_xgb = summarize_seeds(results["supervised"])
    summary_fused = summarize_seeds(results["fused"])
    
    logger.info("UEBA Baseline:\n" + summary_ueba.to_string())
    logger.info("Supervised (Augmented):\n" + summary_xgb.to_string())
    logger.info("Fused:\n" + summary_fused.to_string())
    
    summary_fused.to_csv(eval_dir / "fused_5seed_summary.csv")


if __name__ == "__main__":
    main()
