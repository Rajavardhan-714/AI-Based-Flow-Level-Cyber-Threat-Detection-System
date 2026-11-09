"""
Generate Decision Threshold Calibration Artifact (Phase 13 / Milestone v1.3).

Evaluates the production hybrid detector on the natural test set at the calibrated
decision threshold (0.45) and outputs reports/benchmarks/threshold_calibration.json
for Model Health reporting.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, precision_score, recall_score

# Step 6: Build all paths strictly from PROJECT_ROOT
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.models.robust_fusion import RobustRiskFuser


# Step 1: VERBATIM copy of get_risk_scores from scripts/run_evasion_benchmark.py (lines 73-84)
# Copied to avoid importing scripts.run_evasion_benchmark and triggering module-level logging.basicConfig
def get_risk_scores(model: Any, X: np.ndarray) -> np.ndarray:
    """Safely extract threat risk probabilities across model types."""
    if hasattr(model, "predict_risk"):
        return np.asarray(model.predict_risk(X), dtype=np.float32)
    elif hasattr(model, "predict_proba"):
        probs = model.predict_proba(X)
        return np.asarray(probs[:, 1], dtype=np.float32)
    elif hasattr(model, "predict"):
        return np.asarray(model.predict(X), dtype=np.float32)
    else:
        raise AttributeError(f"Model {type(model)} does not provide risk prediction method.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate decision threshold calibration metrics for Sentinel AI Model Health."
    )
    parser.add_argument(
        "--expect",
        type=str,
        default=None,
        help="Optional expected counts as 'TP,FP,TN,FN'. Halts with error on mismatch.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    data_path = PROJECT_ROOT / "data" / "processed" / "std_test.parquet"
    train_path = PROJECT_ROOT / "data" / "processed" / "std_train.parquet"
    models_dir = PROJECT_ROOT / "saved_models"
    output_path = PROJECT_ROOT / "reports" / "benchmarks" / "threshold_calibration.json"

    print(f"Loading test dataset from {data_path}...")
    test_df = pd.read_parquet(data_path)

    # Step 2: Use the exact feature column list and ordering from Phase 10 adversarial training
    # Verified against scripts/run_evasion_benchmark.py (lines 155-156) and std_train.parquet
    exclude = {"Label", "is_attack", "MetricGroup"}
    train_df = pd.read_parquet(train_path)
    train_feature_cols = [c for c in train_df.columns if c not in exclude]
    test_feature_cols = [c for c in test_df.columns if c not in exclude]

    assert train_feature_cols == test_feature_cols, (
        "Column mismatch between std_train.parquet and std_test.parquet!"
    )
    feature_cols = test_feature_cols

    print("Subsampling 50,000 flows representing natural traffic distribution (seed=42)...")
    sample = test_df.sample(n=50000, random_state=42)
    X_eval = sample[feature_cols].to_numpy(dtype=np.float32)
    y_true = sample["is_attack"].to_numpy(dtype=int)

    print("Loading production model artifacts...")
    hardened_xgb = joblib.load(models_dir / "xgb_adversarial_model.joblib")
    ueba = joblib.load(models_dir / "ueba_model.joblib")
    robust_fuser = RobustRiskFuser.load(models_dir / "robust_fusion_model.pkl")

    # Assertions on feature dimension
    assert len(feature_cols) == 77, f"Expected 77 features, got {len(feature_cols)}"
    assert X_eval.shape[1] == 77, f"Expected 77 columns in X_eval, got {X_eval.shape[1]}"

    # XGBoost feature dimension check
    assert hasattr(hardened_xgb, "n_features_in_") and hardened_xgb.n_features_in_ == 77, (
        f"XGB model missing n_features_in_ or value != 77 (got {getattr(hardened_xgb, 'n_features_in_', None)})"
    )

    # Step 4: Strict assertion on UEBA feature dimension (checks ueba or ueba.model)
    ueba_n_in = getattr(ueba, "n_features_in_", None) or getattr(getattr(ueba, "model", None), "n_features_in_", None)
    assert ueba_n_in is not None and ueba_n_in == 77, (
        f"Strict assertion failed: UEBA model is missing n_features_in_ or value != 77 (got {ueba_n_in})"
    )

    print("Scoring flows through hybrid ensemble...")
    ueba_probs = get_risk_scores(ueba, X_eval)
    xgb_probs = get_risk_scores(hardened_xgb, X_eval)

    # Step 2: RobustRiskFuser.fuse() argument order verification:
    # Source (src/models/robust_fusion.py:69): def fuse(self, ueba_scores, supervised_scores)
    # Arg 1 is ueba_scores (Isolation Forest), Arg 2 is supervised_scores (XGBoost)
    fused_scores = robust_fuser.fuse(ueba_probs, xgb_probs)

    threshold = float(robust_fuser.threshold)  # 0.45
    y_pred = (fused_scores >= threshold).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    prec = float(precision_score(y_true, y_pred, zero_division=0))
    rec = float(recall_score(y_true, y_pred, zero_division=0))
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0

    print(f"Computed counts: TP={tp}, FP={fp}, TN={tn}, FN={fn}")

    # Step 3: Handle --expect argument if supplied
    if args.expect is not None:
        try:
            parts = [int(p.strip()) for p in args.expect.split(",")]
            if len(parts) != 4:
                raise ValueError("Expected 4 comma-separated integers: TP,FP,TN,FN")
            exp_tp, exp_fp, exp_tn, exp_fn = parts
        except Exception as parse_err:
            print(f"Error parsing --expect '{args.expect}': {parse_err}", file=sys.stderr)
            sys.exit(1)

        actual_counts = (int(tp), int(fp), int(tn), int(fn))
        expected_counts = (exp_tp, exp_fp, exp_tn, exp_fn)
        if actual_counts != expected_counts:
            print(
                f"ERROR: Counts mismatch with --expect!\n"
                f"  Expected (TP, FP, TN, FN): {expected_counts}\n"
                f"  Actual   (TP, FP, TN, FN): {actual_counts}",
                file=sys.stderr,
            )
            sys.exit(1)
        print(f"PASS: Counts exactly match --expect {expected_counts}")

    # Step 4: Measured distribution metrics
    n_benign = int(tn + fp)
    n_attack = int(tp + fn)
    total_flows = int(len(y_true))
    attack_fraction = round(n_attack / total_flows, 4)

    # Step 5: Plain language fields and distinct false-alarm measures
    flagged_total = int(fp + tp)
    flagged_not_attack_share = round(fp / flagged_total, 4) if flagged_total > 0 else 0.0
    false_alarm_rate = round(fpr, 4)

    n_flagged_ratio = round(flagged_total / fp) if fp > 0 else 0
    n_normal_ratio = round((tn + fp) / fp) if fp > 0 else 0

    calibration_data = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "test_dataset_path": str(data_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "sample_size": total_flows,
        "measured_distribution": {
            "n_benign": n_benign,
            "n_attack": n_attack,
            "attack_fraction": attack_fraction,
        },
        "decision_threshold": threshold,
        "suspicious_lower_bound": 0.35,
        "confusion_matrix": {
            "true_positives": int(tp),
            "false_positives": int(fp),
            "true_negatives": int(tn),
            "false_negatives": int(fn),
        },
        "metrics": {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "false_alarm_rate": false_alarm_rate,
            "flagged_not_attack_share": flagged_not_attack_share,
        },
        "plain_language_summary": {
            "precision_plain": f"{round(prec * 100, 1)}% of flagged flows were genuine attacks in testing",
            "flagged_not_attack_share_sentence": f"About 1 in {n_flagged_ratio} flagged flows was not an attack in testing",
            "false_alarm_rate_sentence": f"About 1 in {n_normal_ratio} normal flows was wrongly flagged in testing",
            "recall_plain": f"Successfully detected {round(rec * 100, 1)}% of all attack flows",
        },
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(calibration_data, f, indent=2)

    print(f"Calibration metrics successfully saved to {output_path}")


if __name__ == "__main__":
    main()

