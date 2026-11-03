import json
import logging
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import precision_score, recall_score, f1_score, roc_auc_score, average_precision_score, confusion_matrix
from xgboost import XGBClassifier
from src.data_generation.load_real_data import load_cic_ids2017, load_unsw_nb15

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

def prepare_cross_dataset():
    logger.info("Loading D1 (CIC-IDS2017)...")
    d1 = load_cic_ids2017(Path('Data Sets/CIC-IDS2017'))
    
    logger.info("Loading D2 (UNSW-NB15)...")
    d2 = load_unsw_nb15(Path('Data Sets/UNSW-NB15'))
    
    # Selected mapped features
    mapped_features = ['proto_mapped', 'duration_s', 'fwd_pkts', 'bwd_pkts', 'packets_per_sec', 'fwd_pkt_share', 'no_reply', 'mean_iat_s']
    
    logger.info(f"D1 total rows after filter: {len(d1)}")
    logger.info(f"D2 total rows after filter: {len(d2)}")
    
    # One-hot encode proto_mapped
    d1 = pd.get_dummies(d1, columns=['proto_mapped'], dtype=float)
    d2 = pd.get_dummies(d2, columns=['proto_mapped'], dtype=float)
    
    # Ensure both have same proto_mapped columns
    proto_cols = ['proto_mapped_tcp', 'proto_mapped_udp', 'proto_mapped_icmp', 'proto_mapped_other']
    for col in proto_cols:
        if col not in d1.columns: d1[col] = 0.0
        if col not in d2.columns: d2[col] = 0.0
        
    final_features = ['duration_s', 'fwd_pkts', 'bwd_pkts', 'packets_per_sec', 'fwd_pkt_share', 'no_reply', 'mean_iat_s'] + proto_cols
    
    # Split D1
    train_val_df, test_df = train_test_split(d1, test_size=0.15, stratify=d1['Label'], random_state=42)
    train_df, val_df = train_test_split(train_val_df, test_size=0.15/0.85, stratify=train_val_df['Label'], random_state=42)
    
    logger.info(f"D1 Train Rows: {len(train_df)}")
    logger.info(f"D1 Val Rows: {len(val_df)}")
    logger.info(f"D1 Test Rows: {len(test_df)}")
    
    # Log1p transforms
    log1p_cols = ['packets_per_sec', 'duration_s', 'mean_iat_s', 'fwd_pkts', 'bwd_pkts']
    for df in [train_df, val_df, test_df, d2]:
        for col in log1p_cols:
            df[col] = np.log1p(df[col])
            
    # Scaler
    scaler = StandardScaler()
    train_df[final_features] = scaler.fit_transform(train_df[final_features])
    val_df[final_features] = scaler.transform(val_df[final_features])
    test_df[final_features] = scaler.transform(test_df[final_features])
    d2[final_features] = scaler.transform(d2[final_features])
    
    # Output Table
    counts_df = pd.DataFrame({
        'Train': train_df['Label'].value_counts(),
        'Val': val_df['Label'].value_counts(),
        'Test': test_df['Label'].value_counts()
    }).fillna(0).astype(int)
    
    rare_classes = ['Heartbleed', 'Sql Injection', 'Infiltration', 'Web Attack - Sql Injection']
    rare_train = counts_df.loc[counts_df.index.isin(rare_classes), 'Train'].sum()
    rare_val = counts_df.loc[counts_df.index.isin(rare_classes), 'Val'].sum()
    rare_test = counts_df.loc[counts_df.index.isin(rare_classes), 'Test'].sum()
    counts_df.loc['--- RARE GROUP TOTAL ---'] = [rare_train, rare_val, rare_test]
    
    print("\n--- FINAL PER-CLASS SPLIT TABLE ---")
    print(counts_df.to_string())
    
    print("\n--- FINAL MAPPED FEATURE LIST ---")
    print(final_features)
    
    print("\n--- ROW COUNTS AFTER FILTERING ---")
    print(f"D1: {len(d1)}")
    print(f"D2: {len(d2)}")

    # ── Evaluation: Zero-Shot Transfer on UNSW-NB15 (D2) ──
    logger.info("Training cross-dataset model on D1 mapped features...")
    X_tr = train_df[final_features].values
    y_tr = train_df['is_attack'].values
    X_te = test_df[final_features].values
    y_te = test_df['is_attack'].values
    X_d2 = d2[final_features].values
    y_d2 = d2['is_attack'].values

    def compute_metrics(y_true, y_pred, y_prob):
        prec = float(precision_score(y_true, y_pred, zero_division=0))
        rec = float(recall_score(y_true, y_pred, zero_division=0))
        f1 = float(f1_score(y_true, y_pred, zero_division=0))
        pr_auc = float(average_precision_score(y_true, y_prob)) if y_prob is not None else 0.0
        roc_auc = float(roc_auc_score(y_true, y_prob)) if y_prob is not None else 0.0
        tn, fp, fn, tp = confusion_matrix(y_true, y_pred).ravel()
        fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0
        return {
            "precision": prec,
            "recall": rec,
            "f1": f1,
            "roc_auc": roc_auc,
            "pr_auc": pr_auc,
            "fpr": fpr,
            "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn)
        }

    xgb = XGBClassifier(n_estimators=100, max_depth=6, learning_rate=0.05, random_state=42, eval_metric="auc", n_jobs=-1)
    xgb.fit(X_tr, y_tr)

    d1_preds = xgb.predict(X_te)
    d1_probs = xgb.predict_proba(X_te)[:, 1]
    d1_metrics = compute_metrics(y_te, d1_preds, d1_probs)

    d2_preds = xgb.predict(X_d2)
    d2_probs = xgb.predict_proba(X_d2)[:, 1]
    d2_metrics = compute_metrics(y_d2, d2_preds, d2_probs)

    results = {
        "aligned_features": final_features,
        "d1_train_samples": int(len(train_df)),
        "d1_test_samples": int(len(test_df)),
        "d2_unsw_samples": int(len(d2)),
        "models": {
            "XGBoost": {
                "d1_test": d1_metrics,
                "d2_zero_shot_unsw": d2_metrics
            }
        }
    }

    eval_dir = Path("evaluation_results")
    eval_dir.mkdir(exist_ok=True)
    with open(eval_dir / "cross_dataset_results.json", "w") as f:
        json.dump(results, f, indent=2)

    logger.info(f"Cross-dataset evaluation complete. Saved to {eval_dir / 'cross_dataset_results.json'}")
    logger.info(f"D1 Test F1: {d1_metrics['f1']:.4f}, D2 Zero-Shot UNSW-NB15 F1: {d2_metrics['f1']:.4f}")
    
if __name__ == "__main__":
    prepare_cross_dataset()
