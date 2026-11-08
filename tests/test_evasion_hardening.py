"""
Integration and Verification Tests for Phase 10: Adversarial Evasion Hardening
(ADV-01, ADV-02, ADV-03, ADV-04)
"""

import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from scripts.run_evasion_benchmark import run_evasion_benchmark


@pytest.fixture(scope="module")
def benchmark_results():
    """Ensure benchmark runner executes and produces valid artifacts."""
    output_dir = Path("reports/benchmarks")
    json_path = output_dir / "evasion_hardening_benchmark.json"

    # If already generated from real data and valid, load it; otherwise run benchmark
    if json_path.exists():
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if "adv_02_verified" in data:
            return data

    # Run benchmark with sample size 10000 (fast and statistically representative)
    return run_evasion_benchmark(
        data_dir="data/processed",
        models_dir="saved_models",
        output_dir="reports/benchmarks",
        sample_size=10000,
        mock=False,
        retrain=False,
    )


def test_evasion_runner_execution(tmp_path):
    """CLI runner executes cleanly in mock mode and generates both JSON and MD artifacts."""
    res = run_evasion_benchmark(
        models_dir=str(tmp_path / "models"),
        output_dir=str(tmp_path / "reports"),
        mock=True,
        sample_size=2000,
    )

    assert "unhardened_baseline" in res
    assert "hardened_model" in res
    assert (tmp_path / "reports" / "evasion_hardening_benchmark.json").exists()
    assert (tmp_path / "reports" / "evasion_hardening_benchmark.md").exists()


def test_evasion_artifacts_integrity(benchmark_results):
    """Artifact schema contains required comparison metrics and verification flags."""
    assert "unhardened_baseline" in benchmark_results
    assert "hardened_model" in benchmark_results
    assert "comparison" in benchmark_results
    assert len(benchmark_results["comparison"]) >= 4

    report_md = Path("reports/benchmarks/evasion_hardening_benchmark.md")
    assert report_md.exists()
    content = report_md.read_text(encoding="utf-8")
    assert "ADV-02" in content
    assert "ADV-03" in content
    assert "ADV-04" in content


def test_evasion_robustness_target(benchmark_results):
    """Target ADV-02: Hardened hybrid model F1 >= 0.85 at alpha = 0.2."""
    alpha_02_f1 = benchmark_results["alpha_02_hardened_f1"]
    assert alpha_02_f1 >= 0.85, f"Hardened F1 at alpha=0.2 ({alpha_02_f1:.4f}) did not achieve 0.85 threshold."
    assert benchmark_results["adv_02_verified"] is True


def test_clean_performance_floor(benchmark_results):
    """Target ADV-03: Clean test F1 drops by at most 0.02 (floor >= 0.9735)."""
    clean_f1 = benchmark_results["clean_f1_hardened"]
    clean_drop = benchmark_results["clean_drop"]

    assert clean_drop <= 0.02, f"Clean performance drop ({clean_drop:.4f}) exceeded 0.02 bound."
    assert clean_f1 >= 0.9735, f"Clean F1 ({clean_f1:.4f}) fell below minimum floor 0.9735."
    assert benchmark_results["adv_03_verified"] is True


def test_v11_codebase_integrity():
    """Target ADV-04: FeatureAligner and v1.1 transfer code have zero modifications."""
    feature_aligner_p = Path("src/features/feature_aligner.py")
    transfer_trainer_p = Path("src/models/transfer_trainer.py")

    assert feature_aligner_p.exists()
    assert transfer_trainer_p.exists()

    git_bin = shutil.which("git") or r"C:\Program Files\Git\cmd\git.exe"
    res = subprocess.run(
        [git_bin, "diff", "--name-only", "HEAD", "--", str(feature_aligner_p), str(transfer_trainer_p)],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0
    diff_output = res.stdout.strip().splitlines()
    assert "src/features/feature_aligner.py" not in diff_output
    assert "src/models/transfer_trainer.py" not in diff_output

