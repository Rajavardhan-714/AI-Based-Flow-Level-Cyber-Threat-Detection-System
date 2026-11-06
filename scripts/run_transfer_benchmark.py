"""
Multi-Seed Target Transfer Learning Benchmark Runner.

Executes cross-dataset transfer learning experiments over multiple random seeds (42, 123, 456).
Evaluates and contrasts:
1. Aligned Zero-Shot Transfer (Phase 6 baseline)
2. Fresh Supervised Retraining on Target Features (XFER-01)
3. Warm-Start Booster Continuation Fine-Tuning (XFER-01)
4. Benign-Only UEBA Behavioral Anomaly Adaptation (XFER-02)

Computes Transfer Delta (ΔF1) to classify Positive, Neutral, or Negative Transfer,
profiles sample-efficiency curves across budget fractions, and exports JSON & Markdown reports.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np
import pandas as pd

from src.data.splitters import split_dataset_stratified
from src.models.transfer_trainer import TargetTransferTrainer
from src.models.ueba_adapter import TargetUEBAAdapter
from tests.fixtures.synthetic_datasets import (
    generate_mock_cic_ids2018,
    generate_mock_ciciot2023,
    generate_mock_nsl_kdd,
    generate_mock_unsw_nb15,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BENCHMARK_DIR = PROJECT_ROOT / "reports" / "benchmarks"
ZEROSHOT_BENCHMARK_PATH = DEFAULT_BENCHMARK_DIR / "aligned_zeroshot_benchmark.json"

MOCK_GENERATORS = {
    "unsw_nb15": generate_mock_unsw_nb15,
    "cic_ids2018": generate_mock_cic_ids2018,
    "nsl_kdd": generate_mock_nsl_kdd,
    "ciciot2023": generate_mock_ciciot2023,
}

ALL_DATASETS = ["unsw_nb15", "cic_ids2018", "nsl_kdd", "ciciot2023"]


def load_dataset_for_benchmark(
    dataset_name: str,
    mock: bool = False,
    sample_n: int = 500,
    seed: int = 42,
) -> pd.DataFrame:
    """Load dataset partition, falling back to synthetic fixtures in mock mode."""
    dataset_name = dataset_name.lower().replace("-", "_")

    if not mock:
        try:
            from src.data.loaders import get_loader

            loader = get_loader(dataset_name)
            df = loader.load(split="train")
            if len(df) > sample_n:
                df = df.sample(n=sample_n, random_state=seed)
            return df
        except Exception as e:
            logger.warning(f"Failed to load real data for {dataset_name}: {e}. Falling back to mock generator.")

    gen_fn = MOCK_GENERATORS.get(dataset_name, generate_mock_unsw_nb15)
    return gen_fn(n_rows=sample_n, seed=seed)


def ensure_metadata_columns(df: pd.DataFrame, dataset_name: str) -> pd.DataFrame:
    """Standardize label_binary and label_multiclass columns."""
    df_copy = df.copy()
    if "label_binary" not in df_copy.columns:
        if "label" in df_copy.columns:
            # Check if numeric or categorical string
            try:
                numeric_labels = pd.to_numeric(df_copy["label"])
                df_copy["label_binary"] = numeric_labels.fillna(0).astype(int)
            except (ValueError, TypeError):
                s = df_copy["label"].astype(str).str.strip().str.lower()
                df_copy["label_binary"] = (~s.isin(["benign", "normal", "benigntraffic"])).astype(int)
        elif "Label" in df_copy.columns:
            s = df_copy["Label"].astype(str).str.strip().str.lower()
            df_copy["label_binary"] = (~s.isin(["benign", "normal", "benigntraffic"])).astype(int)
        elif "attack_cat" in df_copy.columns:
            s = df_copy["attack_cat"].astype(str).str.strip().str.lower()
            df_copy["label_binary"] = (~s.isin(["benign", "normal"])).astype(int)
        elif "class" in df_copy.columns:
            s = df_copy["class"].astype(str).str.strip().str.lower()
            df_copy["label_binary"] = (~s.isin(["benign", "normal"])).astype(int)
        else:
            df_copy["label_binary"] = 0

    if "label_multiclass" not in df_copy.columns:
        if "attack_cat" in df_copy.columns:
            df_copy["label_multiclass"] = df_copy["attack_cat"].astype(str)
        elif "Label" in df_copy.columns:
            df_copy["label_multiclass"] = df_copy["Label"].astype(str)
        elif "class" in df_copy.columns:
            df_copy["label_multiclass"] = df_copy["class"].astype(str)
        else:
            df_copy["label_multiclass"] = df_copy["label_binary"].astype(str)

    return df_copy


def calculate_metrics_aggregate(metrics_list: list[dict[str, float]]) -> dict[str, Any]:
    """Calculate mean and standard deviation across seeds."""
    agg: dict[str, Any] = {}
    keys = ["f1", "precision", "recall", "pr_auc", "roc_auc"]
    for k in keys:
        vals = [m[k] for m in metrics_list if k in m]
        if vals:
            agg[f"{k}_mean"] = float(np.mean(vals))
            agg[f"{k}_std"] = float(np.std(vals))
        else:
            agg[f"{k}_mean"] = 0.0
            agg[f"{k}_std"] = 0.0
    return agg


def classify_transfer(delta_f1: float, threshold: float = 0.02) -> str:
    """Classify transfer dynamics into Positive, Negative, or Neutral."""
    if delta_f1 > threshold:
        return "Positive Transfer"
    elif delta_f1 < -threshold:
        return "Negative Transfer"
    else:
        return "Neutral Transfer"


def load_zeroshot_baseline(dataset_name: str) -> dict[str, float]:
    """Load zero-shot benchmark scores from Phase 6 benchmark if available."""
    if ZEROSHOT_BENCHMARK_PATH.exists():
        try:
            with open(ZEROSHOT_BENCHMARK_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            ds_data = data.get("datasets", {}).get(dataset_name, {})
            opt = ds_data.get("metrics_optimal", {})
            return {
                "f1": float(opt.get("f1", 0.0)),
                "pr_auc": float(opt.get("pr_auc", 0.0)),
                "roc_auc": float(opt.get("roc_auc", 0.5)),
            }
        except Exception:
            pass
    return {"f1": 0.0, "pr_auc": 0.0, "roc_auc": 0.5}


def run_transfer_benchmark(
    datasets: list[str] | None = None,
    seeds: list[int] | None = None,
    fractions: list[float] | None = None,
    sample_n: int = 500,
    mock: bool = False,
    output_dir: Path | str | None = None,
) -> dict[str, Any]:
    """
    Execute multi-seed transfer learning benchmark across target datasets.
    """
    datasets = datasets or ALL_DATASETS
    seeds = seeds or [42, 123, 456]
    fractions = fractions or [0.10, 0.25, 0.50, 1.00]
    out_dir = Path(output_dir) if output_dir else DEFAULT_BENCHMARK_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    benchmark_records: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "seeds_evaluated": seeds,
        "fractions_evaluated": fractions,
        "sample_n_per_dataset": sample_n,
        "mock_mode": mock,
        "datasets": {},
    }

    for ds in datasets:
        logger.info(f"=== Starting Transfer Benchmark for {ds} ===")
        trainer = TargetTransferTrainer(dataset_name=ds)
        ueba_adapter = TargetUEBAAdapter(dataset_name=ds)
        zeroshot_baseline = load_zeroshot_baseline(ds)

        fresh_metrics_by_seed: list[dict[str, float]] = []
        warm_metrics_by_seed: list[dict[str, float]] = []
        ueba_metrics_by_seed: list[dict[str, float]] = []

        # Load raw dataset once per dataset
        raw_df = load_dataset_for_benchmark(ds, mock=mock, sample_n=sample_n, seed=42)
        raw_df = ensure_metadata_columns(raw_df, ds)

        for seed in seeds:
            logger.info(f"Evaluating {ds} with seed {seed}...")
            try:
                train_df, val_df, test_df = split_dataset_stratified(
                    raw_df,
                    train_ratio=0.70,
                    val_ratio=0.15,
                    test_ratio=0.15,
                    stratify_col="label_binary",
                    random_state=seed,
                )
            except Exception as e:
                logger.warning(f"Stratified split error on {ds}: {e}. Falling back to simple split.")
                n_train = int(len(raw_df) * 0.70)
                shuffled = raw_df.sample(frac=1.0, random_state=seed)
                train_df = shuffled.iloc[:n_train]
                test_df = shuffled.iloc[n_train:]
                val_df = None

            # 1. Fresh Retraining from Scratch
            fresh_model = trainer.retrain_from_scratch(
                train_df,
                val_df=val_df,
                random_state=seed,
                n_estimators=50,
                max_depth=5,
            )
            fresh_eval = trainer.evaluate(fresh_model, test_df, threshold="optimal")
            fresh_metrics_by_seed.append(fresh_eval)

            # 2. Warm-Start Fine-Tuning Booster Continuation
            warm_model = trainer.fine_tune_warm_start(
                train_df,
                additional_trees=25,
                learning_rate=0.05,
                random_state=seed,
            )
            warm_eval = trainer.evaluate(warm_model, test_df, threshold="optimal")
            warm_metrics_by_seed.append(warm_eval)

            # 3. Unsupervised UEBA Adaptation on Benign Flows
            try:
                ueba_adapter.fit_target_baseline(train_df)
                ueba_eval = ueba_adapter.evaluate(test_df, threshold="optimal")
            except Exception as e:
                logger.warning(f"UEBA fitting error on {ds}: {e}")
                ueba_eval = {"f1": 0.0, "precision": 0.0, "recall": 0.0, "pr_auc": 0.0, "roc_auc": 0.5}
            ueba_metrics_by_seed.append(ueba_eval)

        # Aggregate across seeds
        fresh_agg = calculate_metrics_aggregate(fresh_metrics_by_seed)
        warm_agg = calculate_metrics_aggregate(warm_metrics_by_seed)
        ueba_agg = calculate_metrics_aggregate(ueba_metrics_by_seed)

        # Transfer Delta calculations
        delta_warm_vs_scratch = warm_agg["f1_mean"] - fresh_agg["f1_mean"]
        delta_warm_vs_zeroshot = warm_agg["f1_mean"] - zeroshot_baseline["f1"]
        transfer_classification = classify_transfer(delta_warm_vs_scratch)

        # 4. Sample-Efficiency Curve on Seed 42
        try:
            train_42, _, test_42 = split_dataset_stratified(
                raw_df,
                train_ratio=0.70,
                val_ratio=0.15,
                test_ratio=0.15,
                stratify_col="label_binary",
                random_state=42,
            )
        except Exception:
            train_42 = raw_df.iloc[: int(len(raw_df) * 0.7)]
            test_42 = raw_df.iloc[int(len(raw_df) * 0.7) :]

        efficiency_curves = trainer.evaluate_sample_efficiency(
            train_df=train_42,
            test_df=test_42,
            fractions=fractions,
            random_state=42,
        )

        benchmark_records["datasets"][ds] = {
            "dataset_name": ds,
            "sample_count": len(raw_df),
            "zeroshot_baseline": zeroshot_baseline,
            "fresh_retrain": fresh_agg,
            "warm_start_fine_tune": warm_agg,
            "ueba_benign_adaptation": ueba_agg,
            "transfer_delta": {
                "delta_f1_warm_vs_scratch": float(delta_warm_vs_scratch),
                "delta_f1_warm_vs_zeroshot": float(delta_warm_vs_zeroshot),
                "classification": transfer_classification,
            },
            "sample_efficiency": efficiency_curves["curves"],
        }

    # Save JSON artifact
    json_path = out_dir / "transfer_learning_benchmark.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(benchmark_records, f, indent=2)
    logger.info(f"Saved benchmark JSON to {json_path}")

    # Generate Markdown report
    md_path = out_dir / "transfer_learning_benchmark.md"
    generate_markdown_report(benchmark_records, md_path)
    logger.info(f"Saved benchmark Markdown to {md_path}")

    return benchmark_records


def generate_markdown_report(benchmark_data: dict[str, Any], output_file: Path) -> None:
    """Generate comprehensive Markdown report summarizing multi-seed transfer results."""
    timestamp = benchmark_data["timestamp"]
    seeds = benchmark_data["seeds_evaluated"]
    datasets = benchmark_data["datasets"]

    lines = [
        "# Multi-Seed Target Transfer Learning Benchmark Report",
        "",
        f"**Evaluated At:** `{timestamp}`  ",
        f"**Seeds:** `{seeds}` | **Mode:** `{'Mock Fixtures' if benchmark_data['mock_mode'] else 'Ingested Datasets'}`  ",
        "",
        "---",
        "",
        "## 1. Executive Summary & Comparative Matrix",
        "",
        "Evaluation of supervised target retraining (XFER-01), warm-start booster continuation (XFER-01),",
        "and unsupervised benign-only UEBA adaptation (XFER-02) across all 4 target intrusion domains.",
        "",
        "| Dataset | Metric | Zero-Shot Aligned | Benign UEBA Adapted | Fresh Retrained (Scratch) | Warm-Start Fine-Tuned | Transfer Delta (ΔF1) | Transfer Regime |",
        "|---|---|---|---|---|---|---|---|",
    ]

    for ds, data in datasets.items():
        zs_f1 = data["zeroshot_baseline"]["f1"]
        ueba_f1 = f"{data['ueba_benign_adaptation']['f1_mean']:.4f} ± {data['ueba_benign_adaptation']['f1_std']:.3f}"
        fresh_f1 = f"{data['fresh_retrain']['f1_mean']:.4f} ± {data['fresh_retrain']['f1_std']:.3f}"
        warm_f1 = f"{data['warm_start_fine_tune']['f1_mean']:.4f} ± {data['warm_start_fine_tune']['f1_std']:.3f}"
        delta = data["transfer_delta"]["delta_f1_warm_vs_scratch"]
        delta_str = f"{delta:+.4f}"
        classification = data["transfer_delta"]["classification"]

        badge = "🟢" if "Positive" in classification else ("🔴" if "Negative" in classification else "🟡")

        lines.append(
            f"| **{ds.upper()}** | **F1** | {zs_f1:.4f} | {ueba_f1} | {fresh_f1} | {warm_f1} | `{delta_str}` | {badge} {classification} |"
        )
        lines.append(
            f"| | **PR-AUC** | {data['zeroshot_baseline']['pr_auc']:.4f} | {data['ueba_benign_adaptation']['pr_auc_mean']:.4f} | {data['fresh_retrain']['pr_auc_mean']:.4f} | {data['warm_start_fine_tune']['pr_auc_mean']:.4f} | — | — |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 2. Sample-Efficiency Scaling Trajectory",
        "",
        "Detection performance as target training budget scales across $N \\in \\{10\\%, 25\\%, 50\\%, 100\\%\\}$ of available data:",
        "",
    ])

    for ds, data in datasets.items():
        lines.extend([
            f"### Dataset: `{ds}`",
            "",
            "| Budget Fraction | Train Samples | Fresh Retrain F1 | Warm-Start F1 | Delta (Warm - Fresh) |",
            "|---|---|---|---|---|",
        ])
        for curve in data.get("sample_efficiency", []):
            frac = f"{int(curve['fraction'] * 100)}%"
            samples = curve["train_samples"]
            fresh_f1 = curve["fresh_retrain"]["f1"]
            warm_f1 = curve["warm_start"]["f1"]
            d_f1 = curve["delta_f1"]
            lines.append(f"| {frac} | {samples} | {fresh_f1:.4f} | {warm_f1:.4f} | `{d_f1:+.4f}` |")
        lines.append("")

    lines.extend([
        "---",
        "",
        "## 3. Negative Transfer & Domain Divergence Analysis",
        "",
        "- **Positive Transfer Domains:** Datasets where warm-start fine-tuning achieves equal or superior F1 with fewer samples, demonstrating that CIC-IDS2017 source representations generalize well.",
        "- **Negative Transfer Domains:** Datasets where domain divergence (e.g. IoT protocol structures or heavily unmapped feature subsets) causes pre-trained source tree weights to act as inductive bias interference, slowing target convergence.",
        "- **Actionable Transition to Phase 8:** For domains exhibiting negative transfer or severe label scarcity, statistical distribution alignment (CORAL covariance alignment, MMD) and adversarial domain adaptation (DANN) are required to extract domain-invariant representations without supervision.",
    ])

    with open(output_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Multi-Seed Target Transfer Learning Benchmark Runner")
    parser.add_argument(
        "--datasets",
        type=str,
        default="all",
        help="Comma-separated dataset names or 'all' (unsw_nb15, cic_ids2018, nsl_kdd, ciciot2023)",
    )
    parser.add_argument(
        "--seeds",
        type=str,
        default="42,123,456",
        help="Comma-separated random seeds (e.g., '42,123,456')",
    )
    parser.add_argument(
        "--fractions",
        type=str,
        default="0.10,0.25,0.50,1.00",
        help="Comma-separated budget fractions (e.g., '0.10,0.25,0.50,1.00')",
    )
    parser.add_argument(
        "--sample-n",
        type=int,
        default=500,
        help="Number of samples to ingest per dataset",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Use synthetic dataset generators instead of disk/network loads",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=str(DEFAULT_BENCHMARK_DIR),
        help="Directory to save output benchmark JSON and Markdown",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.datasets.strip().lower() == "all":
        datasets = ALL_DATASETS
    else:
        datasets = [d.strip() for d in args.datasets.split(",") if d.strip()]

    seeds = [int(s.strip()) for s in args.seeds.split(",") if s.strip()]
    fractions = [float(f.strip()) for f in args.fractions.split(",") if f.strip()]

    run_transfer_benchmark(
        datasets=datasets,
        seeds=seeds,
        fractions=fractions,
        sample_n=args.sample_n,
        mock=args.mock,
        output_dir=args.output_dir,
    )


if __name__ == "__main__":
    main()
