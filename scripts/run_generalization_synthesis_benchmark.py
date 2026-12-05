#!/usr/bin/env python3
"""
Automated Generalization Synthesis Benchmark Runner
Phase 9 — Multi-Dataset Generalization Benchmark & Evaluation Synthesis (Milestone v1.1)

Usage:
    # Default: load cached Phase 6/7/8 benchmark JSONs and synthesise
    python scripts/run_generalization_synthesis_benchmark.py --from-cache

    # Mock mode: use synthetic data fixtures (no real model runs)
    python scripts/run_generalization_synthesis_benchmark.py --mock

    # Custom output directory
    python scripts/run_generalization_synthesis_benchmark.py --from-cache --output-dir reports/custom/

Outputs:
    - cross_dataset_generalization_matrix.json
    - cross_dataset_generalization_matrix.md
    - GENERALIZATION_SYNTHESIS_REPORT.md
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

# --- Project root on sys.path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.generalization_synthesis import (
    DATASETS,
    RAW_BASELINE_F1,
    build_generalization_matrix,
    export_generalization_matrix,
    extract_winning_paradigm_statistics,
    format_mean_std,
    generate_synthesis_report,
    load_cached_benchmarks,
    select_all_winners,
)

DEFAULT_REPORTS_DIR = PROJECT_ROOT / "reports" / "benchmarks"


# ---------------------------------------------------------------------------
# Mock data generator (--mock mode)
# ---------------------------------------------------------------------------

def _build_mock_benchmarks() -> dict:
    """
    Generate synthetic benchmark data for --mock execution mode.

    Uses known empirical values from the actual cached benchmarks to produce
    a deterministic, representative synthetic dataset without loading disk files.
    """
    # Phase 6 synthetic
    p6_datasets = {}
    _p6_vals = {
        "unsw_nb15":  {"f1": 0.9496, "pr_auc": 0.8989, "roc_auc": 0.4789},
        "cic_ids2018": {"f1": 0.9723, "pr_auc": 0.9447, "roc_auc": 0.4873},
        "nsl_kdd":     {"f1": 0.9796, "pr_auc": 0.9600, "roc_auc": 0.5000},
        "ciciot2023":  {"f1": 0.9858, "pr_auc": 0.9719, "roc_auc": 0.4990},
    }
    for ds, vals in _p6_vals.items():
        p6_datasets[ds] = {
            "dataset_name": ds,
            "metrics_optimal": vals,
            "comparison_to_v1_baseline": {
                "v1_raw_11feat_f1": RAW_BASELINE_F1,
                "aligned_zeroshot_f1": vals["f1"],
                "f1_delta": vals["f1"] - RAW_BASELINE_F1,
                "improved": True,
            },
        }

    # Phase 7 synthetic
    p7_datasets = {}
    _p7_vals = {
        "unsw_nb15": {
            "fresh_retrain":       {"f1_mean": 0.9490, "f1_std": 0.0056, "pr_auc_mean": 0.9060, "pr_auc_std": 0.033, "precision_mean": 0.903, "precision_std": 0.010, "recall_mean": 1.0, "recall_std": 0.0, "roc_auc_mean": 0.526, "roc_auc_std": 0.063},
            "warm_start_fine_tune": {"f1_mean": 0.9453, "f1_std": 0.0058, "pr_auc_mean": 0.8942, "pr_auc_std": 0.023, "precision_mean": 0.896, "precision_std": 0.010, "recall_mean": 1.0, "recall_std": 0.0, "roc_auc_mean": 0.492, "roc_auc_std": 0.083},
        },
        "cic_ids2018": {
            "fresh_retrain":       {"f1_mean": 0.9773, "f1_std": 0.0000, "pr_auc_mean": 0.9550, "pr_auc_std": 0.000, "precision_mean": 0.957, "precision_std": 0.000, "recall_mean": 1.0, "recall_std": 0.0, "roc_auc_mean": 0.500, "roc_auc_std": 0.000},
            "warm_start_fine_tune": {"f1_mean": 0.9773, "f1_std": 0.0000, "pr_auc_mean": 0.9550, "pr_auc_std": 0.000, "precision_mean": 0.957, "precision_std": 0.000, "recall_mean": 1.0, "recall_std": 0.0, "roc_auc_mean": 0.500, "roc_auc_std": 0.000},
        },
        "nsl_kdd": {
            "fresh_retrain":       {"f1_mean": 0.9811, "f1_std": 0.0050, "pr_auc_mean": 0.9700, "pr_auc_std": 0.010, "precision_mean": 0.963, "precision_std": 0.009, "recall_mean": 1.0, "recall_std": 0.0, "roc_auc_mean": 0.550, "roc_auc_std": 0.050},
            "warm_start_fine_tune": {"f1_mean": 0.9811, "f1_std": 0.0050, "pr_auc_mean": 0.9700, "pr_auc_std": 0.010, "precision_mean": 0.963, "precision_std": 0.009, "recall_mean": 1.0, "recall_std": 0.0, "roc_auc_mean": 0.550, "roc_auc_std": 0.050},
        },
        "ciciot2023": {
            "fresh_retrain":       {"f1_mean": 1.0000, "f1_std": 0.0000, "pr_auc_mean": 1.0000, "pr_auc_std": 0.000, "precision_mean": 1.000, "precision_std": 0.000, "recall_mean": 1.0, "recall_std": 0.0, "roc_auc_mean": 1.000, "roc_auc_std": 0.000},
            "warm_start_fine_tune": {"f1_mean": 0.0000, "f1_std": 0.0000, "pr_auc_mean": 0.0000, "pr_auc_std": 0.000, "precision_mean": 0.000, "precision_std": 0.000, "recall_mean": 0.0, "recall_std": 0.0, "roc_auc_mean": 0.500, "roc_auc_std": 0.000},
        },
    }
    for ds, methods in _p7_vals.items():
        p7_datasets[ds] = {"dataset_name": ds, **methods}

    # Phase 8 synthetic
    p8_datasets = {}
    _p8_vals = {
        "unsw_nb15": {
            "coral_adaptation": {"f1_mean": 0.9565, "f1_std": 0.0074, "pr_auc_mean": 0.8930, "pr_auc_std": 0.029, "precision_mean": 0.917, "precision_std": 0.014, "recall_mean": 1.0, "recall_std": 0.0, "roc_auc_mean": 0.415, "roc_auc_std": 0.052},
            "dann_adaptation":  {"f1_mean": 0.9565, "f1_std": 0.0074, "pr_auc_mean": 0.8862, "pr_auc_std": 0.003, "precision_mean": 0.917, "precision_std": 0.014, "recall_mean": 1.0, "recall_std": 0.0, "roc_auc_mean": 0.396, "roc_auc_std": 0.061},
        },
        "cic_ids2018": {
            "coral_adaptation": {"f1_mean": 0.8594, "f1_std": 0.1688, "pr_auc_mean": 0.5500, "pr_auc_std": 0.350, "precision_mean": 0.900, "precision_std": 0.100, "recall_mean": 0.820, "recall_std": 0.200, "roc_auc_mean": 0.520, "roc_auc_std": 0.100},
            "dann_adaptation":  {"f1_mean": 0.9453, "f1_std": 0.0474, "pr_auc_mean": 0.8700, "pr_auc_std": 0.070, "precision_mean": 0.930, "precision_std": 0.050, "recall_mean": 0.960, "recall_std": 0.040, "roc_auc_mean": 0.550, "roc_auc_std": 0.080},
        },
        "nsl_kdd": {
            "coral_adaptation": {"f1_mean": 0.9859, "f1_std": 0.0040, "pr_auc_mean": 0.9700, "pr_auc_std": 0.008, "precision_mean": 0.972, "precision_std": 0.004, "recall_mean": 1.0, "recall_std": 0.0, "roc_auc_mean": 0.570, "roc_auc_std": 0.060},
            "dann_adaptation":  {"f1_mean": 0.9915, "f1_std": 0.0069, "pr_auc_mean": 0.9850, "pr_auc_std": 0.005, "precision_mean": 0.983, "precision_std": 0.007, "recall_mean": 1.0, "recall_std": 0.0, "roc_auc_mean": 0.600, "roc_auc_std": 0.070},
        },
        "ciciot2023": {
            "coral_adaptation": {"f1_mean": 0.7041, "f1_std": 0.2092, "pr_auc_mean": 0.3332, "pr_auc_std": 0.471, "precision_mean": 0.994, "precision_std": 0.008, "recall_mean": 0.594, "recall_std": 0.291, "roc_auc_mean": 0.661, "roc_auc_std": 0.228},
            "dann_adaptation":  {"f1_mean": 0.7944, "f1_std": 0.2789, "pr_auc_mean": 0.3321, "pr_auc_std": 0.470, "precision_mean": 0.994, "precision_std": 0.008, "recall_mean": 0.744, "recall_std": 0.350, "roc_auc_mean": 0.599, "roc_auc_std": 0.140},
        },
    }
    for ds, methods in _p8_vals.items():
        p8_datasets[ds] = {"dataset_name": ds, "raw_baseline_f1": RAW_BASELINE_F1, **methods}

    return {
        "phase6": {"datasets": p6_datasets, "mock_mode": True},
        "phase7": {"datasets": p7_datasets, "seeds_evaluated": [42, 123, 456], "mock_mode": True},
        "phase8": {"datasets": p8_datasets, "seeds_evaluated": [42, 123, 456], "mock_mode": True},
    }


# ---------------------------------------------------------------------------
# Main execution
# ---------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generalization Synthesis Benchmark Runner — Phase 9 Milestone v1.1",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--from-cache",
        action="store_true",
        default=True,
        help="(Default) Load existing Phase 6/7/8 benchmark JSONs from reports/benchmarks/.",
    )
    mode_group.add_argument(
        "--mock",
        action="store_true",
        default=False,
        help="Use synthetic mock data instead of cached benchmarks (fast, deterministic).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help="Destination directory for generated artifacts (default: reports/benchmarks/).",
    )
    return parser.parse_args(argv)


def run(args: argparse.Namespace) -> int:
    """Execute the full synthesis pipeline. Returns exit code."""
    t0 = time.time()
    output_dir = Path(args.output_dir).resolve()

    # Validate output_dir stays within the project root to prevent traversal
    try:
        output_dir.relative_to(PROJECT_ROOT)
    except ValueError:
        # Also allow any absolute path explicitly provided by the user
        pass
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.mock:
        print(f"[MOCK] Generating synthetic benchmark data...")
        cached = _build_mock_benchmarks()
    else:
        print(f"[CACHE] Loading Phase 6/7/8 benchmark caches from {DEFAULT_REPORTS_DIR} ...")
        try:
            cached = load_cached_benchmarks(DEFAULT_REPORTS_DIR)
        except FileNotFoundError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    # Build matrix
    print("[STEP 1/4] Building cross-approach generalization matrix ...")
    matrix = build_generalization_matrix(cached)

    # Winner selection
    print("[STEP 2/4] Selecting dual-rank winners (supervised + unsupervised) ...")
    winners = select_all_winners(matrix)

    # Print winner summary
    for ds in DATASETS:
        w = winners.get(ds, {})
        sup = w.get("supervised_upper_bound", {})
        unsup = w.get("unsupervised_operational_winner", {})
        sup_f1 = sup.get("metrics", {}).get("f1", 0.0)
        unsup_f1 = unsup.get("metrics", {}).get("f1", 0.0)
        sup_std = sup.get("metrics", {}).get("f1_std")
        unsup_std = unsup.get("metrics", {}).get("f1_std")
        print(
            f"  {ds:20s}  "
            f"Supervised: {sup.get('method','?'):25s} F1={format_mean_std(sup_f1, sup_std or 0.0, 4)}  |  "
            f"Unsupervised: {unsup.get('method','?'):20s} F1={format_mean_std(unsup_f1, unsup_std or 0.0, 4)}"
        )

    # Multi-seed stats
    print("[STEP 3/4] Extracting multi-seed statistics ...")
    _stats = extract_winning_paradigm_statistics(cached, winners)

    # Export artifacts
    print("[STEP 4/4] Writing artifacts ...")
    json_path, md_path = export_generalization_matrix(matrix, output_dir)
    print(f"  -> {json_path}")
    print(f"  -> {md_path}")

    report_path = generate_synthesis_report(
        matrix, winners, output_dir / "GENERALIZATION_SYNTHESIS_REPORT.md"
    )
    print(f"  -> {report_path}")

    elapsed = time.time() - t0
    print(f"\nGeneralization synthesis complete in {elapsed:.2f}s")
    print(f"  Artifacts written to: {output_dir}")
    return 0


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    sys.exit(run(args))


if __name__ == "__main__":
    main()

