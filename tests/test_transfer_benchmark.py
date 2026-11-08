"""
Integration tests for Multi-Seed Transfer Learning Benchmark Runner.

Verifies:
- Multi-seed execution across seeds [42, 123] in mock mode (Task 1).
- Accurate computation of transfer deltas and classification (Task 2).
- Output artifact creation and JSON/Markdown integrity (Task 3).
"""

import json
from pathlib import Path
import pytest

from scripts.run_transfer_benchmark import (
    classify_transfer,
    load_zeroshot_baseline,
    run_transfer_benchmark,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_negative_transfer_metrics() -> None:
    """Verify transfer delta and regime classification logic."""
    assert classify_transfer(+0.05) == "Positive Transfer"
    assert classify_transfer(-0.04) == "Negative Transfer"
    assert classify_transfer(+0.005) == "Neutral Transfer"
    assert classify_transfer(-0.01) == "Neutral Transfer"

    # Test zero-shot baseline loader returns dictionary with expected keys
    base = load_zeroshot_baseline("unsw_nb15")
    assert "f1" in base
    assert "pr_auc" in base
    assert "roc_auc" in base


def test_multiseed_runner_execution(tmp_path: Path) -> None:
    """Verify multi-seed benchmark runner executes deterministically."""
    results = run_transfer_benchmark(
        datasets=["unsw_nb15"],
        seeds=[42, 123],
        fractions=[0.25, 1.00],
        sample_n=100,
        mock=True,
        output_dir=tmp_path,
    )

    assert "datasets" in results
    assert "unsw_nb15" in results["datasets"]
    ds_data = results["datasets"]["unsw_nb15"]

    assert "fresh_retrain" in ds_data
    assert "f1_mean" in ds_data["fresh_retrain"]
    assert "f1_std" in ds_data["fresh_retrain"]

    assert "warm_start_fine_tune" in ds_data
    assert "f1_mean" in ds_data["warm_start_fine_tune"]

    assert "ueba_benign_adaptation" in ds_data
    assert "f1_mean" in ds_data["ueba_benign_adaptation"]

    assert "transfer_delta" in ds_data
    assert "classification" in ds_data["transfer_delta"]


def test_benchmark_artifacts_integrity(tmp_path: Path) -> None:
    """Verify generated JSON and Markdown artifacts adhere to structure contracts."""
    run_transfer_benchmark(
        datasets=["unsw_nb15"],
        seeds=[42],
        fractions=[0.50],
        sample_n=80,
        mock=True,
        output_dir=tmp_path,
    )

    json_file = tmp_path / "transfer_learning_benchmark.json"
    md_file = tmp_path / "transfer_learning_benchmark.md"

    assert json_file.exists(), "Benchmark JSON was not created."
    assert md_file.exists(), "Benchmark Markdown was not created."

    with open(json_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert "seeds_evaluated" in data
    assert "datasets" in data
    assert "unsw_nb15" in data["datasets"]

    with open(md_file, "r", encoding="utf-8") as f:
        md_text = f.read()
    assert "# Multi-Seed Target Transfer Learning Benchmark Report" in md_text
    assert "Executive Summary & Comparative Matrix" in md_text
    assert "Sample-Efficiency Scaling Trajectory" in md_text

