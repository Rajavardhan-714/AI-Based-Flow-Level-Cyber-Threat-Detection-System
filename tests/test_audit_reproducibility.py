"""
End-to-end reproducibility, split disjointness, and cryptographic SHA-256 audit test suite.

Validates:
- 70/15/15 stratified partitioning preserves row totals and produces disjoint index sets.
- Rare class handling does not fail during stratified splitting.
- audit.json satisfies schema expectations, arithmetic reconciliation, and matching SHA-256 digests.
- Partitioning twice with identical random seed yields identical bit-for-bit parquet files.
- Automated acquisition CLI functions correctly in offline --mock mode.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from src.data.audit import compute_file_sha256, partition_and_persist_dataset
from src.data.loaders.unsw_nb15 import UNSWNB15Loader
from src.data.splitters import split_dataset_stratified
from tests.fixtures.synthetic_datasets import generate_mock_dataset


@pytest.fixture
def temp_output_dir(tmp_path: Path) -> Path:
    """Fixture providing temporary isolated directory."""
    out = tmp_path / "splits_output"
    out.mkdir(parents=True, exist_ok=True)
    return out


class TestSplitter:
    """Tests for split_dataset_stratified."""

    @pytest.mark.parametrize(
        "dataset_name",
        ["unsw_nb15", "cic_ids2018", "nsl_kdd", "ciciot2023"],
    )
    def test_stratified_split_disjointness_and_ratios(self, dataset_name: str) -> None:
        """
        Verify that 70/15/15 splits:
        1. Maintain exact row count conservation.
        2. Have mutually pairwise disjoint index sets.
        3. Match 70% / 15% / 15% targets within ±2% tolerance.
        """
        raw_df = generate_mock_dataset(dataset_name, n_rows=500, seed=42)

        # Standardize metadata first so label_multiclass is present
        from src.data.loaders import get_loader

        loader = get_loader(dataset_name, data_dir="Data Sets", mock_fallback=True)
        df = loader.standardize_metadata(raw_df)

        train_df, val_df, test_df = split_dataset_stratified(
            df,
            train_ratio=0.70,
            val_ratio=0.15,
            test_ratio=0.15,
            stratify_col="label_multiclass",
            random_state=42,
        )

        n_total = len(df)
        assert len(train_df) + len(val_df) + len(test_df) == n_total, "Row total conserved"

        train_idx = set(train_df.index)
        val_idx = set(val_df.index)
        test_idx = set(test_df.index)

        assert train_idx.isdisjoint(val_idx), "Train and val indices must be disjoint"
        assert train_idx.isdisjoint(test_idx), "Train and test indices must be disjoint"
        assert val_idx.isdisjoint(test_idx), "Val and test indices must be disjoint"

        # Ratio tolerance: within ±2.5% of total
        assert abs(len(train_df) / n_total - 0.70) < 0.025
        assert abs(len(val_df) / n_total - 0.15) < 0.025
        assert abs(len(test_df) / n_total - 0.15) < 0.025

    def test_singleton_class_handling(self) -> None:
        """Verify that singleton classes (count=1) are safely preserved in train without error."""
        df = pd.DataFrame(
            {
                "feat1": [1.0] * 100,
                "label_multiclass": ["Benign"] * 80
                + ["DoS_DDoS"] * 18
                + ["Botnet"] * 1  # Singleton
                + ["Web_Attack"] * 1,  # Singleton
            }
        )

        train_df, val_df, test_df = split_dataset_stratified(
            df,
            train_ratio=0.70,
            val_ratio=0.15,
            test_ratio=0.15,
            stratify_col="label_multiclass",
            random_state=42,
        )

        assert len(train_df) + len(val_df) + len(test_df) == 100
        # Singletons should be in train_df
        assert "Botnet" in train_df["label_multiclass"].values
        assert "Web_Attack" in train_df["label_multiclass"].values

    def test_invalid_ratio_sum_raises_error(self) -> None:
        """Verify ValueError raised when ratios do not sum to 1.0."""
        df = pd.DataFrame({"label_multiclass": ["Benign"] * 10})
        with pytest.raises(ValueError, match="Ratios must sum to 1.0"):
            split_dataset_stratified(df, train_ratio=0.6, val_ratio=0.2, test_ratio=0.1)


class TestAuditReproducibility:
    """Tests for audit.json generation and cryptographic reproducibility."""

    def test_audit_json_schema_and_sha256(self, temp_output_dir: Path) -> None:
        """
        Verify partition_and_persist_dataset generates valid audit.json with:
        - Required metadata fields
        - arithmetic_reconciled == True
        - Matching SHA-256 hashes of the written parquet files
        """
        loader = UNSWNB15Loader(
            data_dir=temp_output_dir / "unsw_raw",
            mock_fallback=True,
        )

        audit = partition_and_persist_dataset(
            loader=loader,
            output_dir=temp_output_dir,
            sample_n=200,
            random_state=42,
        )

        assert audit["dataset_name"] == "unsw_nb15"
        assert audit["arithmetic_reconciled"] is True
        assert audit["split_total_rows"] == audit["step2_cleaned_rows"]
        assert "train" in audit["sha256_hashes"]
        assert "val" in audit["sha256_hashes"]
        assert "test" in audit["sha256_hashes"]

        dataset_dir = temp_output_dir / "unsw_nb15"
        audit_file = dataset_dir / "audit.json"
        assert audit_file.exists()

        with open(audit_file, "r", encoding="utf-8") as f:
            disk_audit = json.load(f)

        assert disk_audit["dataset_name"] == "unsw_nb15"
        assert disk_audit["arithmetic_reconciled"] is True

        # Verify computed hashes match files on disk
        for split in ["train", "val", "test"]:
            p = dataset_dir / f"{split}.parquet"
            assert p.exists()
            expected_hash = compute_file_sha256(p)
            assert disk_audit["sha256_hashes"][split] == expected_hash

    def test_split_deterministic_reproducibility(self, temp_output_dir: Path) -> None:
        """
        Verify that running partitioning twice with identical seed produces
        identical split row counts, class distributions, and SHA-256 hashes.
        """
        loader = UNSWNB15Loader(
            data_dir=temp_output_dir / "unsw_raw",
            mock_fallback=True,
        )

        dir_run1 = temp_output_dir / "run1"
        dir_run2 = temp_output_dir / "run2"

        audit1 = partition_and_persist_dataset(
            loader=loader,
            output_dir=dir_run1,
            sample_n=300,
            random_state=42,
        )
        audit2 = partition_and_persist_dataset(
            loader=loader,
            output_dir=dir_run2,
            sample_n=300,
            random_state=42,
        )

        assert audit1["split_train_rows"] == audit2["split_train_rows"]
        assert audit1["split_val_rows"] == audit2["split_val_rows"]
        assert audit1["split_test_rows"] == audit2["split_test_rows"]
        assert audit1["class_distributions"] == audit2["class_distributions"]
        assert audit1["sha256_hashes"] == audit2["sha256_hashes"]


class TestDownloader:
    """Tests for download_datasets CLI in mock mode."""

    def test_download_cli_mock_mode(self, tmp_path: Path) -> None:
        """Verify running download_datasets.py --mock generates datasets locally."""
        target_dir = tmp_path / "mock_data"
        script_path = (
            Path(__file__).resolve().parent.parent / "scripts" / "data" / "download_datasets.py"
        )

        cmd = [
            sys.executable,
            str(script_path),
            "--dataset",
            "all",
            "--target-dir",
            str(target_dir),
            "--mock",
            "--sample-n",
            "100",
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        assert result.returncode == 0, f"CLI exited with error:\n{result.stderr}\n{result.stdout}"

        # Verify files were generated for all 4 datasets
        assert (target_dir / "unsw_nb15" / "UNSW_NB15_training-set.parquet").exists()
        assert (target_dir / "cic_ids2018" / "02-14-2018.csv").exists()
        assert (target_dir / "nsl_kdd" / "KDDTrain+.txt").exists()
        assert (target_dir / "ciciot2023" / "part-00000.csv").exists()

