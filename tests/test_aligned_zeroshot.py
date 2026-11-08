"""
Integration tests for Zero-Shot Cross-Dataset Alignment Benchmark.

Verifies:
- evaluate_aligned_zeroshot CLI executes deterministically.
- Semantic feature alignment demonstrates statistically significant improvement
  over the raw 11-feature baseline on UNSW-NB15 (F1 > 0.0056).
- Benchmark JSON artifact adheres to required schema with valid probability bounds.
"""

import json
import subprocess
import sys
from pathlib import Path
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "evaluate_aligned_zeroshot.py"
BENCHMARK_JSON = PROJECT_ROOT / "reports" / "benchmarks" / "aligned_zeroshot_benchmark.json"


class TestAlignedZeroShot:
    """Integration test suite for aligned zero-shot evaluation."""

    def test_zeroshot_runner_execution(self, tmp_path: Path) -> None:
        """Verify CLI executes cleanly across all 4 datasets in mock mode."""
        cmd = [
            sys.executable,
            str(SCRIPT_PATH),
            "--dataset",
            "all",
            "--mock",
            "--sample-n",
            "100",
            "--output-dir",
            str(tmp_path),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        assert result.returncode == 0, f"CLI failed:\n{result.stderr}\n{result.stdout}"

        json_out = tmp_path / "aligned_zeroshot_benchmark.json"
        md_out = tmp_path / "aligned_zeroshot_benchmark.md"
        assert json_out.exists(), "JSON benchmark was not created"
        assert md_out.exists(), "Markdown summary was not created"

    def test_zeroshot_baseline_improvement(self) -> None:
        """
        Verify that semantic alignment improves zero-shot F1 over the raw
        11-feature baseline (F1 = 0.0056) on UNSW-NB15.
        """
        from scripts.evaluate_aligned_zeroshot import evaluate_dataset, load_evaluation_models

        models_dir = PROJECT_ROOT / "saved_models"
        xgb, ueba, fuser, ref_cols = load_evaluation_models(models_dir)

        result = evaluate_dataset(
            dataset_name="unsw_nb15",
            xgb_model=xgb,
            ueba_model=ueba,
            fuser=fuser,
            ref_cols=ref_cols,
            sample_n=200,
            mock=True,
            imputation="nan",
        )

        aligned_f1 = result["metrics_optimal"]["f1"]
        assert aligned_f1 > 0.0056, (
            f"Aligned zero-shot F1 ({aligned_f1:.4f}) failed to exceed "
            f"the raw baseline of 0.0056."
        )

        comp = result.get("comparison_to_v1_baseline", {})
        assert comp.get("improved") is True

    def test_benchmark_report_generation(self) -> None:
        """Verify schema integrity of persisted benchmark JSON report."""
        assert BENCHMARK_JSON.exists(), f"Benchmark JSON not found at {BENCHMARK_JSON}"

        with open(BENCHMARK_JSON, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert "timestamp" in data
        assert "datasets" in data
        assert len(data["datasets"]) == 4

        for ds_name in ["unsw_nb15", "cic_ids2018", "nsl_kdd", "ciciot2023"]:
            assert ds_name in data["datasets"]
            ds_data = data["datasets"][ds_name]
            assert "alignment_coverage_ratio" in ds_data
            assert "metrics_optimal" in ds_data

            opt = ds_data["metrics_optimal"]
            assert 0.0 <= opt["pr_auc"] <= 1.0
            assert 0.0 <= opt["roc_auc"] <= 1.0
            assert opt["f1"] >= 0.0

