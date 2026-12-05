"""
Tests for src/evaluation/generalization_synthesis.py

Covers Phase 9 Plans 09-01, 09-02, and 09-03:
  - Benchmark cache loader (09-01)
  - Comparative matrix consolidation (09-01)
  - Dual-rank winner selection (09-02)
  - Multi-seed statistical aggregation (09-02)
  - Synthesis report generation (09-03)
  - CLI runner execution (09-03)
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

# --- ensure src/ is importable
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.evaluation.generalization_synthesis import (  # noqa: E402
    RAW_BASELINE_F1,
    DATASETS,
    aggregate_multi_seed_metrics,
    build_generalization_matrix,
    export_generalization_matrix,
    extract_winning_paradigm_statistics,
    format_mean_std,
    generate_synthesis_report,
    load_cached_benchmarks,
    normalize_phase6_record,
    normalize_phase7_record,
    normalize_phase8_record,
    select_all_winners,
    select_dataset_winners,
)

REPORTS_DIR = PROJECT_ROOT / "reports" / "benchmarks"


# ===========================================================================
# Plan 09-01: Cache Loader Tests
# ===========================================================================

class TestBenchmarkCacheLoader:
    """Tests for load_cached_benchmarks."""

    def test_benchmark_cache_loader(self):
        """load_cached_benchmarks parses Phase 6, 7, 8 JSONs successfully."""
        cached = load_cached_benchmarks(REPORTS_DIR)
        assert set(cached.keys()) == {"phase6", "phase7", "phase8"}

        # Each phase must have all 4 datasets
        for phase_key in ("phase6", "phase7", "phase8"):
            ds_map = cached[phase_key].get("datasets", {})
            for ds in DATASETS:
                assert ds in ds_map, f"Dataset '{ds}' missing from {phase_key} cache"

    def test_benchmark_cache_loader_missing_file(self, tmp_path):
        """load_cached_benchmarks raises FileNotFoundError for missing artifacts."""
        with pytest.raises(FileNotFoundError, match="aligned_zeroshot_benchmark"):
            load_cached_benchmarks(tmp_path)

    def test_benchmark_cache_loader_all_datasets_valid(self):
        """All 4 datasets in every phase have non-trivial data."""
        cached = load_cached_benchmarks(REPORTS_DIR)
        for phase_key in ("phase6", "phase7", "phase8"):
            ds_map = cached[phase_key]["datasets"]
            for ds in DATASETS:
                assert isinstance(ds_map[ds], dict), (
                    f"Dataset record for {ds} in {phase_key} is not a dict"
                )

    def test_phase6_schema(self):
        """Phase 6 records contain metrics_optimal with f1, pr_auc, roc_auc."""
        cached = load_cached_benchmarks(REPORTS_DIR)
        for ds in DATASETS:
            rec = cached["phase6"]["datasets"][ds]
            assert "metrics_optimal" in rec, f"Missing metrics_optimal for {ds}"
            opt = rec["metrics_optimal"]
            assert "f1" in opt
            assert "pr_auc" in opt
            assert "roc_auc" in opt

    def test_phase7_schema(self):
        """Phase 7 records contain fresh_retrain and warm_start_fine_tune."""
        cached = load_cached_benchmarks(REPORTS_DIR)
        for ds in DATASETS:
            rec = cached["phase7"]["datasets"][ds]
            assert "fresh_retrain" in rec, f"Missing fresh_retrain for {ds}"
            assert "f1_mean" in rec["fresh_retrain"], f"Missing f1_mean in fresh_retrain for {ds}"

    def test_phase8_schema(self):
        """Phase 8 records contain coral_adaptation and dann_adaptation."""
        cached = load_cached_benchmarks(REPORTS_DIR)
        for ds in DATASETS:
            rec = cached["phase8"]["datasets"][ds]
            assert "coral_adaptation" in rec, f"Missing coral_adaptation for {ds}"
            assert "dann_adaptation" in rec, f"Missing dann_adaptation for {ds}"


# ===========================================================================
# Plan 09-01: Matrix Consolidation Tests
# ===========================================================================

class TestComparativeMatrixConsolidation:
    """Tests for build_generalization_matrix and export."""

    @pytest.fixture(scope="class")
    def cached(self):
        return load_cached_benchmarks(REPORTS_DIR)

    @pytest.fixture(scope="class")
    def matrix(self, cached):
        return build_generalization_matrix(cached)

    def test_tracer_dataset_consolidation(self, matrix):
        """UNSW-NB15 record includes all paradigms: baseline, zero-shot, supervised, adapted."""
        ds_data = matrix["unsw_nb15"]
        records = ds_data["records"]
        paradigms = {r["paradigm"] for r in records}
        # Must include at minimum raw baseline, zero-shot, fresh-retrain, coral, dann
        assert "v1_raw_baseline" in paradigms, "Missing raw baseline paradigm"
        assert "aligned_zero_shot" in paradigms, "Missing aligned_zero_shot paradigm"
        assert any("fresh_retrain" in p for p in paradigms), "Missing fresh_retrain paradigm"
        assert any("coral" in p for p in paradigms), "Missing coral_adaptation paradigm"
        assert any("dann" in p for p in paradigms), "Missing dann_adaptation paradigm"

    def test_comparative_matrix_consolidation(self, matrix):
        """All 4 datasets are present in the consolidated matrix."""
        for ds in DATASETS:
            assert ds in matrix, f"Dataset '{ds}' missing from generalization matrix"
            assert "records" in matrix[ds]
            assert len(matrix[ds]["records"]) > 0, f"No records for dataset '{ds}'"

    def test_comparative_matrix_metrics_completeness(self, matrix):
        """Every record has F1 and PR-AUC fields."""
        for ds in DATASETS:
            for rec in matrix[ds]["records"]:
                assert "f1" in rec, f"Missing f1 in record: {rec}"
                assert "pr_auc" in rec, f"Missing pr_auc in record: {rec}"
                assert isinstance(rec["f1"], float)
                assert isinstance(rec["pr_auc"], float)

    def test_raw_baseline_only_on_unsw(self, matrix):
        """Raw v1.0 baseline record appears only for UNSW-NB15."""
        for ds in DATASETS:
            baseline_records = [
                r for r in matrix[ds]["records"]
                if r.get("paradigm") == "v1_raw_baseline"
            ]
            if ds == "unsw_nb15":
                assert len(baseline_records) == 1
                assert abs(baseline_records[0]["f1"] - RAW_BASELINE_F1) < 1e-6
            else:
                assert len(baseline_records) == 0, (
                    f"Unexpected raw baseline record in {ds}"
                )

    def test_matrix_serialization_artifacts(self, matrix, tmp_path):
        """export_generalization_matrix writes JSON and MD files with content."""
        json_path, md_path = export_generalization_matrix(matrix, tmp_path)

        assert json_path.exists()
        assert md_path.exists()

        # JSON must be parseable with correct structure
        with open(json_path, encoding="utf-8") as fh:
            loaded = json.load(fh)
        for ds in DATASETS:
            assert ds in loaded

        # Markdown must contain table header and all dataset names
        md_text = md_path.read_text(encoding="utf-8")
        assert "| Paradigm |" in md_text
        for ds in DATASETS:
            assert ds.upper().replace("_", "-") in md_text or ds in md_text

    def test_matrix_serialization_non_empty(self, matrix, tmp_path):
        """Exported files have non-trivial size."""
        json_path, md_path = export_generalization_matrix(matrix, tmp_path)
        assert json_path.stat().st_size > 500, "JSON file is suspiciously small"
        assert md_path.stat().st_size > 200, "Markdown file is suspiciously small"

    def test_normalize_phase6_record(self, cached):
        """normalize_phase6_record extracts correct F1 for UNSW-NB15."""
        rec = normalize_phase6_record(cached["phase6"]["datasets"]["unsw_nb15"], "unsw_nb15")
        assert rec["paradigm"] == "aligned_zero_shot"
        assert rec["supervision"] == "unsupervised"
        assert 0.9 < rec["f1"] < 1.0, f"Phase 6 F1 out of expected range: {rec['f1']}"

    def test_normalize_phase7_record(self, cached):
        """normalize_phase7_record extracts f1_mean for fresh_retrain."""
        rec = normalize_phase7_record(
            cached["phase7"]["datasets"]["unsw_nb15"], "fresh_retrain", "unsw_nb15"
        )
        assert rec["supervision"] == "supervised"
        assert "f1" in rec
        assert rec["f1"] > 0.5

    def test_normalize_phase8_record(self, cached):
        """normalize_phase8_record extracts f1_mean for dann_adaptation."""
        rec = normalize_phase8_record(
            cached["phase8"]["datasets"]["nsl_kdd"], "dann_adaptation", "nsl_kdd"
        )
        assert rec["supervision"] == "unsupervised"
        assert "f1" in rec
        assert rec["f1"] > 0.5


# ===========================================================================
# Plan 09-02: Dual-Rank Winner Selection Tests
# ===========================================================================

class TestDualRankWinnerSelection:
    """Tests for select_dataset_winners and select_all_winners."""

    @pytest.fixture(scope="class")
    def matrix(self):
        cached = load_cached_benchmarks(REPORTS_DIR)
        return build_generalization_matrix(cached)

    @pytest.fixture(scope="class")
    def winners(self, matrix):
        return select_all_winners(matrix)

    def test_dual_rank_winner_selection(self, winners):
        """Each dataset has both supervised_upper_bound and unsupervised_operational_winner."""
        for ds in DATASETS:
            assert ds in winners, f"Dataset '{ds}' missing from winners"
            w = winners[ds]
            assert "supervised_upper_bound" in w, f"Missing supervised_upper_bound for {ds}"
            assert "unsupervised_operational_winner" in w, (
                f"Missing unsupervised_operational_winner for {ds}"
            )
            sup = w["supervised_upper_bound"]
            unsup = w["unsupervised_operational_winner"]
            assert sup.get("method") is not None, f"supervised_upper_bound has no method for {ds}"
            assert unsup.get("method") is not None, (
                f"unsupervised_operational_winner has no method for {ds}"
            )

    def test_supervised_winner_is_supervised(self, winners):
        """Supervised upper bound must come from a supervised paradigm."""
        supervised_methods = {"fresh_retrain", "warm_start_fine_tune", "ueba_benign_adaptation"}
        for ds in DATASETS:
            sup = winners[ds]["supervised_upper_bound"]
            assert sup.get("method") in supervised_methods, (
                f"Supervised upper bound for {ds} is '{sup.get('method')}' "
                f"— not a supervised method"
            )

    def test_unsupervised_winner_is_unsupervised(self, winners):
        """Unsupervised operational winner must NOT use target labels."""
        unsupervised_methods = {
            "semantic_alignment", "coral_adaptation", "dann_adaptation", "unadapted_baseline"
        }
        for ds in DATASETS:
            unsup = winners[ds]["unsupervised_operational_winner"]
            method = unsup.get("method")
            assert method in unsupervised_methods, (
                f"Unsupervised winner for {ds} is '{method}' — not an unsupervised method"
            )

    def test_unsupervised_winner_distinction(self, winners):
        """Warm-start and fresh-retrain are strictly excluded from unsupervised winners."""
        excluded = {"fresh_retrain", "warm_start_fine_tune"}
        for ds in DATASETS:
            method = winners[ds]["unsupervised_operational_winner"].get("method")
            assert method not in excluded, (
                f"Supervised method '{method}' selected as unsupervised winner for {ds}"
            )

    def test_dual_rank_tie_breaking(self, matrix):
        """PR-AUC is used as tiebreaker when F1 is equal."""
        # Construct two records with equal F1 but different PR-AUC
        tie_records = {
            "records": [
                {
                    "dataset": "cic_ids2018",
                    "paradigm": "supervised_transfer_fresh_retrain",
                    "method": "fresh_retrain",
                    "supervision": "supervised",
                    "f1": 0.9773,
                    "pr_auc": 0.9000,
                    "roc_auc": 0.5,
                },
                {
                    "dataset": "cic_ids2018",
                    "paradigm": "supervised_transfer_warm_start_fine_tune",
                    "method": "warm_start_fine_tune",
                    "supervision": "supervised",
                    "f1": 0.9773,
                    "pr_auc": 0.9500,  # higher PR-AUC
                    "roc_auc": 0.5,
                },
            ]
        }
        result = select_dataset_winners("cic_ids2018", tie_records)
        sup = result["supervised_upper_bound"]
        # warm_start_fine_tune has better PR-AUC → should win tiebreak
        assert sup["method"] == "warm_start_fine_tune", (
            f"Tiebreaker failed: expected warm_start_fine_tune, got {sup['method']}"
        )

    def test_winner_metrics_present(self, winners):
        """Winner records include F1 and PR-AUC in their metrics dict."""
        for ds in DATASETS:
            for rank_type in ("supervised_upper_bound", "unsupervised_operational_winner"):
                w = winners[ds][rank_type]
                metrics = w.get("metrics", {})
                assert "f1" in metrics, f"Missing F1 in {rank_type} metrics for {ds}"
                assert "pr_auc" in metrics, f"Missing PR-AUC in {rank_type} metrics for {ds}"


# ===========================================================================
# Plan 09-02: Multi-Seed Aggregation Tests
# ===========================================================================

class TestMultiSeedAggregation:
    """Tests for aggregate_multi_seed_metrics and related helpers."""

    def test_winning_method_multi_seed_aggregation(self):
        """Multi-seed aggregation computes correct mean and std (ddof=1)."""
        seed_records = [
            {"f1": 0.95, "pr_auc": 0.90, "roc_auc": 0.52, "precision": 0.93, "recall": 0.98},
            {"f1": 0.96, "pr_auc": 0.91, "roc_auc": 0.53, "precision": 0.94, "recall": 0.99},
            {"f1": 0.97, "pr_auc": 0.92, "roc_auc": 0.54, "precision": 0.95, "recall": 1.00},
        ]
        result = aggregate_multi_seed_metrics(seed_records)

        assert "f1" in result
        assert abs(result["f1"]["mean"] - 0.96) < 1e-9
        expected_std = float(np.std([0.95, 0.96, 0.97], ddof=1))
        assert abs(result["f1"]["std"] - expected_std) < 1e-9

    def test_multi_seed_ddof1_integrity(self):
        """Standard deviation uses sample ddof=1, not population ddof=0."""
        vals = [0.9, 0.92, 0.88]
        seed_records = [{"f1": v} for v in vals]
        result = aggregate_multi_seed_metrics(seed_records)
        expected_ddof1 = float(np.std(vals, ddof=1))
        expected_ddof0 = float(np.std(vals, ddof=0))
        # Must match ddof=1, not ddof=0
        assert abs(result["f1"]["std"] - expected_ddof1) < 1e-9
        assert abs(result["f1"]["std"] - expected_ddof0) > 1e-9

    def test_multi_seed_formatting_helper(self):
        """format_mean_std produces '0.9565 ± 0.0074' style strings."""
        s = format_mean_std(0.9565, 0.0074)
        assert "0.9565" in s
        assert "0.0074" in s
        assert "±" in s

    def test_multi_seed_empty_input(self):
        """aggregate_multi_seed_metrics handles empty list gracefully."""
        result = aggregate_multi_seed_metrics([])
        assert result == {}

    def test_multi_seed_single_record(self):
        """Single-seed std should be 0.0 (not NaN or error)."""
        seed_records = [{"f1": 0.95, "pr_auc": 0.90}]
        result = aggregate_multi_seed_metrics(seed_records)
        assert result["f1"]["std"] == 0.0
        assert result["f1"]["mean"] == pytest.approx(0.95)

    def test_extract_winning_paradigm_statistics(self):
        """extract_winning_paradigm_statistics returns multi-seed data for winning methods."""
        cached = load_cached_benchmarks(REPORTS_DIR)
        matrix = build_generalization_matrix(cached)
        winners = select_all_winners(matrix)
        stats = extract_winning_paradigm_statistics(cached, winners)

        for ds in DATASETS:
            assert ds in stats
            # At least one rank type should have stats
            has_stats = any(
                stats[ds].get(rt) is not None
                for rt in ("supervised_upper_bound", "unsupervised_operational_winner")
            )
            assert has_stats, f"No statistics extracted for {ds}"

    def test_format_mean_std_precision(self):
        """format_mean_std respects the precision parameter."""
        s2 = format_mean_std(0.9565, 0.0074, precision=2)
        assert "0.96" in s2
        s6 = format_mean_std(0.9565, 0.0074, precision=6)
        assert "0.956500" in s6


# ===========================================================================
# Plan 09-03: Synthesis Report Generation Tests
# ===========================================================================

class TestSynthesisReport:
    """Tests for generate_synthesis_report."""

    @pytest.fixture(scope="class")
    def report_path(self, tmp_path_factory):
        tmp = tmp_path_factory.mktemp("reports")
        cached = load_cached_benchmarks(REPORTS_DIR)
        matrix = build_generalization_matrix(cached)
        winners = select_all_winners(matrix)
        return generate_synthesis_report(matrix, winners, tmp / "GENERALIZATION_SYNTHESIS_REPORT.md")

    def test_synthesis_report_generation(self, report_path):
        """generate_synthesis_report creates the report file."""
        assert report_path.exists(), "Report file was not created"
        assert report_path.stat().st_size > 1000, "Report file is suspiciously small"

    def test_report_failure_mode_sections(self, report_path):
        """Report contains all required section headings."""
        text = report_path.read_text(encoding="utf-8")
        required_sections = [
            "Executive Summary",
            "Cross-Paradigm Benchmark Table",
            "Dual-Rank Winners",
            "Domain Shift Failure Mode Taxonomy",
            "Inductive Bias Trap",
            "Production Architectural Guidance",
        ]
        for section in required_sections:
            assert section in text, f"Missing required section: '{section}'"

    def test_report_verbatim_citations(self, report_path):
        """Report contains key empirical values from the benchmark data."""
        text = report_path.read_text(encoding="utf-8")
        # F1 = 0.0056 raw baseline
        assert "0.0056" in text, "Raw baseline F1=0.0056 not cited in report"
        # Delta F1 = -1.0 negative transfer
        assert "−1.0" in text or "-1.0" in text, "ΔF1=−1.0 not cited in report"
        # DANN recovery
        assert "0.7944" in text, "DANN recovery F1=0.7944 not cited in report"

    def test_report_contains_all_datasets(self, report_path):
        """Report covers all 4 datasets."""
        text = report_path.read_text(encoding="utf-8")
        for ds in DATASETS:
            assert ds in text or ds.upper().replace("_", "-") in text, (
                f"Dataset '{ds}' not mentioned in report"
            )

    def test_report_contains_winner_table(self, report_path):
        """Report contains the dual-rank winner table."""
        text = report_path.read_text(encoding="utf-8")
        assert "Supervised Upper Bound" in text
        assert "Unsupervised Operational Winner" in text


# ===========================================================================
# Plan 09-03: CLI Runner Tests
# ===========================================================================

class TestSynthesisRunnerExecution:
    """Tests for scripts/run_generalization_synthesis_benchmark.py."""

    RUNNER = PROJECT_ROOT / "scripts" / "run_generalization_synthesis_benchmark.py"

    def test_runner_script_exists(self):
        """Runner script exists at the expected path."""
        assert self.RUNNER.exists(), f"Runner script not found: {self.RUNNER}"

    def test_synthesis_runner_execution(self, tmp_path):
        """--from-cache mode generates all 3 artifacts with exit code 0."""
        result = subprocess.run(
            [
                sys.executable,
                str(self.RUNNER),
                "--from-cache",
                "--output-dir", str(tmp_path),
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, (
            f"Runner exited with code {result.returncode}\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )
        # Check artifacts
        assert (tmp_path / "cross_dataset_generalization_matrix.json").exists()
        assert (tmp_path / "cross_dataset_generalization_matrix.md").exists()
        assert (tmp_path / "GENERALIZATION_SYNTHESIS_REPORT.md").exists()

    def test_synthesis_runner_mock_mode(self, tmp_path):
        """--mock mode executes successfully with synthetic data."""
        result = subprocess.run(
            [
                sys.executable,
                str(self.RUNNER),
                "--mock",
                "--output-dir", str(tmp_path),
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, (
            f"Mock mode failed with code {result.returncode}\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )
        assert (tmp_path / "cross_dataset_generalization_matrix.json").exists()

    def test_cli_argument_parsing(self):
        """--help does not error and shows usage information."""
        result = subprocess.run(
            [sys.executable, str(self.RUNNER), "--help"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0
        assert "from-cache" in result.stdout or "from-cache" in result.stderr
        assert "output-dir" in result.stdout or "output-dir" in result.stderr

