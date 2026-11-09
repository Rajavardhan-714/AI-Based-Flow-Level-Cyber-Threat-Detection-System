"""
Evaluation Script: Zero-Shot Cross-Dataset Generalization on UNSW-NB15.

Loads the saved CIC-IDS2017 models (UEBA, XGBoost, Calibrated Fusion),
maps UNSW-NB15 flow features into the canonical 77-feature schema using
configs/cross_dataset_mapping.yaml, evaluates detection performance, and
writes metric reports to evaluation_results/.
"""

import argparse
import json
import logging
import pickle
import sys
from pathlib import Path

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import joblib
import pandas as pd

from src.evaluation.metrics import evaluate_classification
from src.features.cross_dataset_split import load_unsw_dataset, map_unsw_to_cic

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def evaluate_cross_dataset(
    data_dir: Path | str | None = None,
    output_dir: Path | str = "evaluation_results",
    config_path: Path | str = "configs/cross_dataset_mapping.yaml",
    models_dir: Path | str = "saved_models",
) -> dict[str, object]:
    """
    Execute zero-shot cross-dataset evaluation of CIC-IDS2017 models on UNSW-NB15.

    Args:
        data_dir: Optional path to UNSW-NB15 raw or parquet data.
        output_dir: Directory where evaluation JSON and CSV should be stored.
        config_path: Path to cross-dataset YAML mapping file.
        models_dir: Directory containing saved model artifacts.

    Returns:
        dict: Evaluation metrics dictionary, or empty status dict if data is absent.
    """
    out_path = Path(output_dir)
    out_path.mkdir(exist_ok=True, parents=True)
    models_path = Path(models_dir)

    logger.info("Checking for UNSW-NB15 dataset files...")
    unsw_df = load_unsw_dataset(data_dir)

    if unsw_df.empty:
        logger.warning(
            "UNSW-NB15 dataset not found locally. Evaluation skipped. "
            "No metrics fabricated or estimated."
        )
        status_record = {
            "status": "SKIPPED",
            "reason": "UNSW-NB15 dataset absent on disk",
            "evaluated_samples": 0,
            "models_evaluated": [],
        }
        with open(out_path / "cross_dataset_unsw_results.json", "w", encoding="utf-8") as f:
            json.dump(status_record, f, indent=2)
        return status_record

    logger.info("Loading pre-trained models and scaler from %s...", models_path)
    xgb_path = models_path / "xgb_model.joblib"
    ueba_path = models_path / "ueba_model.joblib"
    fusion_path = models_path / "fusion_model.pkl"
    scaler_path = models_path / "scaler_full_d1.joblib"
    cols_path = models_path / "full_feature_cols.joblib"

    if not (xgb_path.exists() and ueba_path.exists() and scaler_path.exists()):
        raise FileNotFoundError(f"Required model or scaler missing in {models_path.resolve()}")

    xgb_model = joblib.load(xgb_path)
    ueba_model = joblib.load(ueba_path)
    scaler = joblib.load(scaler_path)
    expected_cols = joblib.load(cols_path)

    fuser = None
    if fusion_path.exists():
        with open(fusion_path, "rb") as f:
            fuser = pickle.load(f)

    logger.info("Mapping UNSW-NB15 features to CIC-IDS2017 77-feature schema...")
    aligned_df, mapped_cols, unmapped_cols = map_unsw_to_cic(
        unsw_df, config_path=config_path, expected_columns_path=cols_path
    )

    logger.info(f"Features mapped ({len(mapped_cols)}): {mapped_cols}")
    logger.info(f"Features unmapped / left as NaN ({len(unmapped_cols)}): {unmapped_cols}")

    if "is_attack" not in aligned_df.columns:
        raise ValueError("Ground truth attack label ('is_attack') could not be resolved.")

    y_true = aligned_df["is_attack"].values
    X_raw = aligned_df[expected_cols].values

    logger.info("Applying pre-fitted D1 scaler (no re-fitting / zero leakage)...")
    X_scaled = scaler.transform(X_raw)

    eval_results: dict[str, object] = {
        "dataset": "UNSW-NB15",
        "total_samples": int(len(aligned_df)),
        "attack_samples": int(y_true.sum()),
        "benign_samples": int((y_true == 0).sum()),
        "mapped_features_count": len(mapped_cols),
        "unmapped_features_count": len(unmapped_cols),
        "mapped_features": mapped_cols,
        "unmapped_features": unmapped_cols,
        "inference_deterministic": True,
        "models": {},
    }

    models_dict: dict[str, object] = {}

    # 1. Supervised Model (XGBoost)
    logger.info("Evaluating Supervised XGBoost on UNSW-NB15 zero-shot...")
    xgb_preds = xgb_model.predict(X_scaled)
    xgb_probs = xgb_model.predict_risk(X_scaled)
    models_dict["Supervised_XGBoost"] = evaluate_classification(
        y_true, xgb_preds, xgb_probs, title="Supervised XGBoost (UNSW-NB15)"
    )

    # 2. UEBA Anomaly Detector (Isolation Forest)
    logger.info("Evaluating UEBA Isolation Forest on UNSW-NB15 zero-shot...")
    ueba_preds = ueba_model.predict(X_scaled)
    ueba_probs = ueba_model.predict_risk(X_scaled)
    models_dict["UEBA_IsolationForest"] = evaluate_classification(
        y_true, ueba_preds, ueba_probs, title="UEBA Isolation Forest (UNSW-NB15)"
    )

    # 3. Calibrated Risk Fusion
    if fuser is not None:
        logger.info("Evaluating Calibrated Late Fusion on UNSW-NB15 zero-shot...")
        fused_probs = fuser.fuse(ueba_probs, xgb_probs)
        fused_preds = (fused_probs >= 0.5).astype(int)
        models_dict["Calibrated_Fusion"] = evaluate_classification(
            y_true, fused_preds, fused_probs, title="Calibrated Fusion (UNSW-NB15)"
        )

    eval_results["models"] = models_dict

    # Write JSON report
    json_path = out_path / "cross_dataset_unsw_results.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(eval_results, f, indent=2)
    logger.info("Saved JSON metrics to %s", json_path)

    # Write CSV summary table
    rows = []
    for m_name, m_metrics in models_dict.items():
        if isinstance(m_metrics, dict):
            row = {"Model": m_name}
            for k in ["Precision", "Recall", "F1", "PR-AUC", "FPR"]:
                if k in m_metrics:
                    row[k] = m_metrics[k]
            rows.append(row)

    csv_path = out_path / "cross_dataset_unsw_results.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    logger.info("Saved CSV metrics to %s", csv_path)

    return eval_results


def main() -> None:
    """Command-line interface entry point."""
    parser = argparse.ArgumentParser(description="Evaluate CIC-IDS2017 models zero-shot on UNSW-NB15.")
    parser.add_argument("--data-dir", type=str, default=None, help="Directory containing UNSW-NB15 files")
    parser.add_argument("--output-dir", type=str, default="evaluation_results", help="Directory for output files")
    parser.add_argument("--config", type=str, default="configs/cross_dataset_mapping.yaml", help="Mapping config YAML")
    parser.add_argument("--models-dir", type=str, default="saved_models", help="Saved models directory")
    args = parser.parse_args()

    try:
        evaluate_cross_dataset(
            data_dir=args.data_dir,
            output_dir=args.output_dir,
            config_path=args.config,
            models_dir=args.models_dir,
        )
    except Exception as exc:
        logger.error("Cross-dataset evaluation failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
