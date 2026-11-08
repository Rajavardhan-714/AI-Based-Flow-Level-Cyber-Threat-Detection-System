"""
Integration tests for Multi-Seed Domain Adaptation Benchmark Runner.

Verifies:
- Multi-seed execution across seeds [42, 123] in mock mode (Task 1).
- Statistical divergence reduction formulas and metrics computation (Task 2).
- Output artifact creation and JSON/Markdown integrity (Task 3).
"""

import json
from pathlib import Path
import pytest
import numpy as np

from scripts.run_domain_adaptation_benchmark import (
    compute_divergence_reduction,
    load_zeroshot_baseline,
    run_domain_adaptation_benchmark,
)
from src.models.coral_adapter import CORALAdapter

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_adaptation_divergence_metrics() -> None:
    """Verify divergence reduction formula and CORAL distance contraction."""
    # Test formula edge cases
    assert compute_divergence_reduction(10.0, 2.0) == 80.0
    assert compute_divergence_reduction(5.0, 5.0) == 0.0
    assert compute_divergence_reduction(0.0, 2.0) == 0.0
    assert compute_divergence_reduction(2.0, 3.0) == 0.0  # Non-negative

    # Test covariance contraction with CORAL
    rng = np.random.default_rng(42)
    Xs = rng.standard_normal((100, 10))
    Xt = rng.standard_normal((100, 10)) * 3.0 + 2.0  # Shifted scale & location

    adapter = CORALAdapter(reg_lambda=1.0)
    adapter.fit(Xs, Xt)
    Xs_adapted = adapter.transform_source(Xs)

    dist_before = adapter.compute_covariance_distance(Xs, Xt)
    dist_after = adapter.compute_covariance_distance(Xs_adapted, Xt)

    reduction = compute_divergence_reduction(dist_before, dist_after)
    assert reduction > 50.0  # Significant covariance contraction
    assert dist_after < dist_before


def test_adaptation_runner_execution(tmp_path: Path) -> None:
    """Verify multi-seed domain adaptation runner executes deterministically in mock mode."""
    results = run_domain_adaptation_benchmark(
        datasets=["unsw_nb15"],
        seeds=[42, 123],
        sample_n=100,
        mock=True,
        epochs=2,
        output_dir=tmp_path,
    )

    assert "datasets" in results
    assert "unsw_nb15" in results["datasets"]
    ds_data = results["datasets"]["unsw_nb15"]

    assert "unadapted_baseline" in ds_data
    assert "coral_adaptation" in ds_data
    assert "dann_adaptation" in ds_data

    assert "f1_mean" in ds_data["coral_adaptation"]
    assert "f1_std" in ds_data["coral_adaptation"]
    assert "f1_mean" in ds_data["dann_adaptation"]

    assert "divergence_reduction" in ds_data
    div = ds_data["divergence_reduction"]
    assert "cov_reduction_pct_mean" in div
    assert "mmd_reduction_pct_mean" in div

    assert "raw_baseline_comparison" in ds_data
    raw_comp = ds_data["raw_baseline_comparison"]
    assert raw_comp["raw_baseline_f1"] == 0.0056
    assert "delta_coral_raw" in raw_comp
    assert raw_comp["coral_f1_mean"] > 0.0056


def test_adaptation_artifacts_integrity(tmp_path: Path) -> None:
    """Verify generated JSON and Markdown artifacts adhere to schema contracts."""
    run_domain_adaptation_benchmark(
        datasets=["unsw_nb15"],
        seeds=[42],
        sample_n=80,
        mock=True,
        epochs=2,
        output_dir=tmp_path,
    )

    json_file = tmp_path / "domain_adaptation_benchmark.json"
    md_file = tmp_path / "domain_adaptation_benchmark.md"

    assert json_file.exists(), "Benchmark JSON was not created."
    assert md_file.exists(), "Benchmark Markdown was not created."

    with open(json_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert "seeds_evaluated" in data
    assert "datasets" in data
    assert "unsw_nb15" in data["datasets"]
    assert "raw_baseline_f1" in data

    with open(md_file, "r", encoding="utf-8") as f:
        md_text = f.read()
    assert "# Multi-Seed Domain Adaptation Benchmark Report" in md_text
    assert "1. Executive Summary & Comparative Matrix" in md_text
    assert "2. Statistical Distribution Divergence Reduction" in md_text
    assert "3. Baseline Comparison & Generalization Assessment" in md_text

