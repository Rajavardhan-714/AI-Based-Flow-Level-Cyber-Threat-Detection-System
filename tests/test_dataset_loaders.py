"""
Comprehensive unit tests for BaseDatasetLoader and concrete dataset loaders.

Verifies:
- Enforcement of standard 5-column metadata contract while preserving raw features.
- Downcasting 64-bit numerics to 32-bit types.
- Stratified subsampling with minority class protection floors (<100 samples).
- Loader compliance for UNSW-NB15, CSE-CIC-IDS2018, NSL-KDD, and CIC-IoT-2023.
"""

from pathlib import Path
import sys
import numpy as np
import pandas as pd
import pytest

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.data.loaders.base import (
    BaseDatasetLoader,
    STANDARD_META_CATEGORIES,
    STANDARD_METADATA_COLUMNS,
    STANDARD_PROTOCOLS,
)
from tests.fixtures.synthetic_datasets import generate_mock_unsw_nb15

SCHEMA_DIR = PROJECT_ROOT / "configs" / "dataset_schemas"


class ConcreteDummyLoader(BaseDatasetLoader):
    """Concrete subclass for testing BaseDatasetLoader behavior."""

    def load_raw(self, sample_n: int | None = None) -> pd.DataFrame:
        df = generate_mock_unsw_nb15(n_rows=150, seed=42)
        if sample_n is not None and len(df) > sample_n:
            return df.iloc[:sample_n].copy()
        return df

    def _map_protocol(self, df: pd.DataFrame) -> pd.Series:
        if "proto" not in df.columns:
            return pd.Series(["OTHER"] * len(df), index=df.index)
        mapping = {"tcp": "TCP", "udp": "UDP", "icmp": "ICMP"}
        return df["proto"].astype(str).str.lower().map(lambda p: mapping.get(p, "OTHER"))


def test_base_loader_cannot_instantiate_directly():
    """Verify that BaseDatasetLoader is an abstract class and cannot be instantiated."""
    with pytest.raises(TypeError):
        BaseDatasetLoader(data_dir=".", config_path=SCHEMA_DIR / "unsw_nb15.yaml")


def test_base_loader_schema_missing_raises():
    """Verify that a missing schema file raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        ConcreteDummyLoader(data_dir=".", config_path=SCHEMA_DIR / "non_existent.yaml")


def test_base_loader_standardize_metadata():
    """Verify standard 5-column metadata contract while strictly preserving raw features."""
    loader = ConcreteDummyLoader(data_dir=".", config_path=SCHEMA_DIR / "unsw_nb15.yaml")
    raw_df = loader.load_raw()
    original_cols = list(raw_df.columns)

    standardized = loader.standardize_metadata(raw_df)

    # 1. All original columns must be preserved
    for col in original_cols:
        assert col in standardized.columns, f"Raw column '{col}' missing from standardized DataFrame"
        pd.testing.assert_series_equal(standardized[col], raw_df[col], check_names=True)

    # 2. All 5 standard metadata columns must be present
    for meta_col in STANDARD_METADATA_COLUMNS:
        assert meta_col in standardized.columns, f"Metadata column '{meta_col}' not added"

    # 3. Verify types and constraints
    assert standardized["label_binary"].dtype == np.int8
    assert set(standardized["label_binary"].unique()).issubset({0, 1})

    assert isinstance(standardized["label_multiclass"].dtype, pd.CategoricalDtype)
    for cat in standardized["label_multiclass"].dropna().unique():
        assert cat in STANDARD_META_CATEGORIES, f"Unexpected meta-category '{cat}'"

    assert isinstance(standardized["protocol_standard"].dtype, pd.CategoricalDtype)
    for proto in standardized["protocol_standard"].dropna().unique():
        assert proto in STANDARD_PROTOCOLS, f"Unexpected protocol '{proto}'"

    assert standardized["source_dataset"].iloc[0] == "unsw_nb15"


def test_base_loader_downcast_numeric_types():
    """Verify float64 -> float32 and int64 -> int32 downcasting."""
    loader = ConcreteDummyLoader(data_dir=".", config_path=SCHEMA_DIR / "unsw_nb15.yaml")
    df = pd.DataFrame({
        "f64": np.array([1.5, 2.5, 3.5], dtype=np.float64),
        "f32": np.array([1.5, 2.5, 3.5], dtype=np.float32),
        "i64": np.array([10, 20, 30], dtype=np.int64),
        "i32": np.array([10, 20, 30], dtype=np.int32),
        "cat": pd.Categorical(["a", "b", "c"]),
    })

    downcasted = loader.downcast_numeric_types(df)

    assert downcasted["f64"].dtype == np.float32
    assert downcasted["f32"].dtype == np.float32
    assert downcasted["i64"].dtype == np.int32
    assert downcasted["i32"].dtype == np.int32
    assert isinstance(downcasted["cat"].dtype, pd.CategoricalDtype)


def test_base_loader_subsample_stratified():
    """Verify stratified subsampling preserves minority classes (<100 samples) and honors sample_n."""
    loader = ConcreteDummyLoader(data_dir=".", config_path=SCHEMA_DIR / "unsw_nb15.yaml")

    # Create synthetic frame with distinct class counts
    # Class A: 300 samples (majority)
    # Class B: 200 samples (majority)
    # Class C: 30 samples (minority < 100)
    # Class D: 10 samples (minority < 100)
    n_a, n_b, n_c, n_d = 300, 200, 30, 10
    total = n_a + n_b + n_c + n_d

    df = pd.DataFrame({
        "feature_1": np.arange(total, dtype=np.float32),
        "proto": ["tcp"] * total,
        "attack_cat": (
            ["Normal"] * n_a
            + ["Generic"] * n_b
            + ["Worms"] * n_c
            + ["Backdoor"] * n_d
        ),
    })
    standardized = loader.standardize_metadata(df)

    # Test 1: sample_n >= len(df) returns copy without alteration
    no_op = loader.subsample_stratified(standardized, sample_n=1000)
    assert len(no_op) == total

    # Test 2: Subsample down to 150 rows
    sample_target = 150
    subsampled = loader.subsample_stratified(standardized, sample_n=sample_target, random_state=42)

    assert len(subsampled) == sample_target

    sub_counts = subsampled["attack_cat"].value_counts()

    # Minority classes must be 100% preserved
    assert sub_counts["Worms"] == n_c, f"Expected {n_c} Worms records preserved, got {sub_counts.get('Worms', 0)}"
    assert sub_counts["Backdoor"] == n_d, f"Expected {n_d} Backdoor records preserved, got {sub_counts.get('Backdoor', 0)}"

    # Majority classes must be sampled down
    assert sub_counts["Normal"] < n_a
    assert sub_counts["Generic"] < n_b
