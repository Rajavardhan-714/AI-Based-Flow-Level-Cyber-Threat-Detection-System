"""
Unit and integration tests for the FeatureAligner engine.

Verifies:
- 5 standard metadata columns are passed through uncorrupted.
- Mathematical derived formulas evaluate safely and accurately.
- Domain proxy derivations (TCP flags, IAT statistics, packet approximations) function correctly.
- Imputation strategies (nan, zero, median) and boolean alignment_mask track missingness.
- All 4 target datasets (UNSW-NB15, CIC-IDS2018, NSL-KDD, CIC-IoT-2023) align without error.
"""

from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from src.data.loaders.base import STANDARD_METADATA_COLUMNS
from src.features.feature_aligner import (
    FeatureAligner,
    CIC_IDS2017_ORDERED_FEATURES,
)
from tests.fixtures.synthetic_datasets import generate_mock_dataset


class TestFeatureAligner:
    """Test suite for FeatureAligner."""

    def test_aligner_metadata_passthrough(self) -> None:
        """Verify that standard 5 metadata columns are strictly preserved."""
        from src.data.loaders import get_loader

        loader = get_loader("unsw_nb15", data_dir="Data Sets", mock_fallback=True)
        raw_df = loader.load(sample_n=100)

        aligner = FeatureAligner("unsw_nb15")
        aligned_df, mask_df = aligner.align(raw_df)

        # Check metadata columns exist and values match
        for col in STANDARD_METADATA_COLUMNS:
            assert col in aligned_df.columns, f"Metadata column {col} missing in aligned DataFrame"
            assert (aligned_df[col].values == raw_df[col].values).all()

        # Check 77 reference features are present
        for feat in CIC_IDS2017_ORDERED_FEATURES:
            assert feat in aligned_df.columns

    def test_proxy_and_formula_derivation(self) -> None:
        """Verify TCP flags and IAT proxies derived from UNSW-NB15 state/timing."""
        from src.data.loaders import get_loader

        loader = get_loader("unsw_nb15", data_dir="Data Sets", mock_fallback=True)
        raw_df = loader.load(sample_n=150)

        aligner = FeatureAligner("unsw_nb15")
        aligned_df, mask_df = aligner.align(raw_df)

        # SYN flag: should be 1 if state in CON/REQ/ACC or synack > 0
        con_mask = raw_df["state"].astype(str).isin(["CON", "REQ", "ACC"])
        assert (aligned_df.loc[con_mask, "SYN Flag Count"] == 1.0).all()

        # FIN flag: should be 1 if state is FIN
        fin_mask = raw_df["state"].astype(str) == "FIN"
        assert (aligned_df.loc[fin_mask, "FIN Flag Count"] == 1.0).all()

        # Flow duration: dur * 1e6
        expected_dur = (raw_df["dur"] * 1e6).astype(np.float32)
        np.testing.assert_allclose(aligned_df["Flow Duration"], expected_dur, rtol=1e-4)

    def test_imputation_and_mask(self) -> None:
        """Verify imputation strategies (nan, zero, median) and boolean mask accuracy."""
        from src.data.loaders import get_loader

        loader = get_loader("nsl_kdd", data_dir="Data Sets", mock_fallback=True)
        raw_df = loader.load(sample_n=50)

        # 1. NaN strategy
        aligner_nan = FeatureAligner("nsl_kdd", imputation_strategy="nan")
        df_nan, mask_nan = aligner_nan.align(raw_df)

        # NSL-KDD has no Active/Idle features -> should be NaN and False in mask
        assert np.isnan(df_nan["Active Mean"].iloc[0])
        assert not mask_nan["Active Mean"].iloc[0]

        # Mapped feature like Flow Duration -> not NaN and True in mask
        assert not np.isnan(df_nan["Flow Duration"].iloc[0])
        assert mask_nan["Flow Duration"].iloc[0]

        # 2. Zero strategy
        aligner_zero = FeatureAligner("nsl_kdd", imputation_strategy="zero")
        df_zero, _ = aligner_zero.align(raw_df)
        assert df_zero["Active Mean"].iloc[0] == 0.0

        # 3. Median strategy
        medians = {"Active Mean": 42.5}
        aligner_med = FeatureAligner("nsl_kdd", imputation_strategy="median", reference_medians=medians)
        df_med, _ = aligner_med.align(raw_df)
        assert df_med["Active Mean"].iloc[0] == 42.5

    @pytest.mark.parametrize(
        "dataset_name",
        ["unsw_nb15", "cic_ids2018", "nsl_kdd", "ciciot2023"],
    )
    def test_align_all_four_datasets(self, dataset_name: str) -> None:
        """Verify all 4 datasets align cleanly to 77 features + 5 metadata columns."""
        from src.data.loaders import get_loader

        loader = get_loader(dataset_name, data_dir="Data Sets", mock_fallback=True)
        raw_df = loader.load(sample_n=100)

        aligner = FeatureAligner(dataset_name)
        aligned_df, mask_df = aligner.align(raw_df)

        # Shape verification
        assert len(aligned_df) == len(raw_df)
        assert len(mask_df) == len(raw_df)

        # Exactly 77 reference features + standard metadata
        for feat in CIC_IDS2017_ORDERED_FEATURES:
            assert feat in aligned_df.columns
            assert feat in mask_df.columns

        for meta in STANDARD_METADATA_COLUMNS:
            assert meta in aligned_df.columns

        coverage = aligner.get_coverage_ratio(mask_df)
        assert coverage > 0.20, f"{dataset_name} coverage ratio unexpectedly low: {coverage}"

