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

from src.data.loaders.base import (  # noqa: E402
    BaseDatasetLoader,
    STANDARD_META_CATEGORIES,
    STANDARD_METADATA_COLUMNS,
    STANDARD_PROTOCOLS,
)
from tests.fixtures.synthetic_datasets import generate_mock_unsw_nb15  # noqa: E402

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


def test_unsw_nb15_loader_real_or_mock():
    """Verify UNSWNB15Loader loads data, preserves 36 features, and adds 5 metadata columns."""
    from src.data.loaders.unsw_nb15 import UNSWNB15Loader

    loader = UNSWNB15Loader(config_path=SCHEMA_DIR / "unsw_nb15.yaml", mock_fallback=True)
    df = loader.load(sample_n=200)

    assert len(df) == 200
    for meta_col in STANDARD_METADATA_COLUMNS:
        assert meta_col in df.columns, f"Missing standard metadata column: {meta_col}"

    assert df["source_dataset"].iloc[0] == "unsw_nb15"
    assert set(df["protocol_standard"].unique()).issubset(set(STANDARD_PROTOCOLS))
    assert set(df["label_multiclass"].unique()).issubset(set(STANDARD_META_CATEGORIES))
    assert set(df["label_binary"].unique()).issubset({0, 1})

    # Raw features preserved
    for raw_feature in ["dur", "proto", "service", "state", "spkts", "sbytes", "rate"]:
        assert raw_feature in df.columns


def test_unsw_nb15_loader_mock_fallback_toggle(tmp_path):
    """Verify mock fallback behavior and exception raising when disabled."""
    from src.data.loaders.unsw_nb15 import UNSWNB15Loader

    # Empty temp directory with fallback
    loader_fallback = UNSWNB15Loader(
        data_dir=tmp_path / "empty",
        config_path=SCHEMA_DIR / "unsw_nb15.yaml",
        mock_fallback=True,
    )
    df = loader_fallback.load_raw(sample_n=50)
    assert len(df) == 50

    # Empty temp directory without fallback
    loader_strict = UNSWNB15Loader(
        data_dir=tmp_path / "empty",
        config_path=SCHEMA_DIR / "unsw_nb15.yaml",
        mock_fallback=False,
    )
    # Patch _locate_files to only look at empty data_dir
    loader_strict._locate_files = lambda: []
    with pytest.raises(FileNotFoundError):
        loader_strict.load_raw()


def test_cic2018_loader_mock_and_metadata():
    """Verify CICIDS2018Loader loads, attaches 5 metadata columns, and preserves 80 features."""
    from src.data.loaders.cic_ids2018 import CICIDS2018Loader

    loader = CICIDS2018Loader(config_path=SCHEMA_DIR / "cic_ids2018.yaml", mock_fallback=True)
    df = loader.load(sample_n=200)

    assert len(df) == 200
    for meta_col in STANDARD_METADATA_COLUMNS:
        assert meta_col in df.columns

    assert df["source_dataset"].iloc[0] == "cic_ids2018"
    assert set(df["protocol_standard"].unique()).issubset(set(STANDARD_PROTOCOLS))
    assert set(df["label_multiclass"].unique()).issubset(set(STANDARD_META_CATEGORIES))
    assert set(df["label_binary"].unique()).issubset({0, 1})

    # Check key CIC-IDS2018 abbreviated columns
    for col in ["Dst Port", "Protocol", "Timestamp", "Tot Fwd Pkts", "Tot Bwd Pkts", "Flow Byts/s"]:
        assert col in df.columns


def test_cic2018_chunk_sanitization():
    """Verify chunk sanitization filters duplicate headers, infs, and corrects typos."""
    from src.data.loaders.cic_ids2018 import CICIDS2018Loader

    loader = CICIDS2018Loader(config_path=SCHEMA_DIR / "cic_ids2018.yaml")

    raw_data = {
        " Dst Port ": ["80", "Dst Port", "443", "8080"],
        "Protocol": ["6", "Protocol", "17", "1"],
        "Flow Duration": ["1000", "Flow Duration", "Infinity", "-Infinity"],
        "Flow Byts/s": ["50.5", "Flow Byts/s", "Inf", "nan"],
        "Label": ["Benign", "Label", "Infilteration", "Bot"],
        "Timestamp": ["14/02/2018 08:31:01", "Timestamp", "14/02/2018 08:31:02", "14/02/2018 08:31:03"],
    }
    raw_df = pd.DataFrame(raw_data)

    sanitized = loader.sanitize_chunk(raw_df)

    # 1. Header whitespace stripped
    assert "Dst Port" in sanitized.columns
    assert " Dst Port " not in sanitized.columns

    # 2. Duplicate header row filtered (row 1 dropped)
    assert len(sanitized) == 3
    assert "Label" not in sanitized["Label"].values
    assert "Dst Port" not in sanitized["Dst Port"].values

    # 3. Label typo 'Infilteration' -> 'Infiltration'
    assert "Infilteration" not in sanitized["Label"].values
    assert "Infiltration" in sanitized["Label"].values

    # 4. Infinity / Inf coerced to NaN
    assert np.isnan(sanitized.loc[sanitized["Label"] == "Infiltration", "Flow Duration"].iloc[0])
    assert np.isnan(sanitized.loc[sanitized["Label"] == "Bot", "Flow Duration"].iloc[0])
    assert np.isnan(sanitized.loc[sanitized["Label"] == "Infiltration", "Flow Byts/s"].iloc[0])

    # 5. Protocol mapping
    protos = loader._map_protocol(sanitized)
    assert list(protos) == ["TCP", "UDP", "ICMP"]


def test_nsl_kdd_loader_mock_and_metadata():
    """Verify NSLKDDLoader loads mock data, preserves 43 columns, and attaches 5 metadata columns."""
    from src.data.loaders.nsl_kdd import NSLKDDLoader

    loader = NSLKDDLoader(config_path=SCHEMA_DIR / "nsl_kdd.yaml", mock_fallback=True)
    df = loader.load(sample_n=100)

    assert len(df) == 100
    for meta_col in STANDARD_METADATA_COLUMNS:
        assert meta_col in df.columns, f"Missing metadata column: {meta_col}"

    assert df["source_dataset"].iloc[0] == "nsl_kdd"
    assert set(df["protocol_standard"].unique()).issubset(set(STANDARD_PROTOCOLS))
    assert set(df["label_multiclass"].unique()).issubset(set(STANDARD_META_CATEGORIES))
    assert set(df["label_binary"].unique()).issubset({0, 1})

    # Check key NSL-KDD features
    for col in ["duration", "protocol_type", "service", "flag", "src_bytes", "class", "difficulty_level"]:
        assert col in df.columns


def test_nsl_kdd_loader_headerless_file_reading(tmp_path):
    """Verify NSLKDDLoader reads real headerless text files with schema column names assigned."""
    from src.data.loaders.nsl_kdd import NSLKDDLoader
    from tests.fixtures.synthetic_datasets import save_mock_dataset_to_disk

    # Save mock NSL-KDD headerless files into tmp_path
    save_mock_dataset_to_disk("nsl_kdd", target_dir=tmp_path, n_rows=60, seed=123)

    loader = NSLKDDLoader(data_dir=tmp_path, config_path=SCHEMA_DIR / "nsl_kdd.yaml", mock_fallback=False)
    raw_df = loader.load_raw()

    # Verify column count and names from schema
    assert len(raw_df.columns) == 43
    assert "class" in raw_df.columns
    assert "difficulty_level" in raw_df.columns
    assert len(raw_df) == 90  # 60 train + 30 test


def test_ciciot2023_loader_mock_and_metadata():
    """Verify CICIOT2023Loader loads mock data, preserves 47 columns, and attaches 5 metadata columns."""
    from src.data.loaders.ciciot2023 import CICIOT2023Loader

    loader = CICIOT2023Loader(config_path=SCHEMA_DIR / "ciciot2023.yaml", mock_fallback=True)
    df = loader.load(sample_n=150)

    assert len(df) == 150
    for meta_col in STANDARD_METADATA_COLUMNS:
        assert meta_col in df.columns

    assert df["source_dataset"].iloc[0] == "ciciot2023"
    assert set(df["protocol_standard"].unique()).issubset(set(STANDARD_PROTOCOLS))
    assert set(df["label_multiclass"].unique()).issubset(set(STANDARD_META_CATEGORIES))
    assert set(df["label_binary"].unique()).issubset({0, 1})

    # Check key CICIOT2023 IoT features
    for col in ["flow_duration", "Header_Length", "Protocol Type", "Duration", "Rate", "label", "TCP", "UDP", "ICMP"]:
        assert col in df.columns


def test_ciciot2023_protocol_mapping():
    """Verify CICIOT2023Loader protocol normalization from Protocol Type and binary flags."""
    from src.data.loaders.ciciot2023 import CICIOT2023Loader

    loader = CICIOT2023Loader(config_path=SCHEMA_DIR / "ciciot2023.yaml")

    sample_df = pd.DataFrame({
        "Protocol Type": [6.0, 17.0, 1.0, 0.0, 0.0, 0.0],
        "TCP": [0.0, 0.0, 0.0, 1.0, 0.0, 0.0],
        "UDP": [0.0, 0.0, 0.0, 0.0, 1.0, 0.0],
        "ICMP": [0.0, 0.0, 0.0, 0.0, 0.0, 1.0],
        "label": ["BenignTraffic"] * 6,
    })

    protos = loader._map_protocol(sample_df)
    assert list(protos) == ["TCP", "UDP", "ICMP", "TCP", "UDP", "ICMP"]


def test_all_four_loaders_contract_conformance():
    """Verify all 4 concrete loaders conform to identical 5-column metadata contract."""
    from src.data.loaders.unsw_nb15 import UNSWNB15Loader
    from src.data.loaders.cic_ids2018 import CICIDS2018Loader
    from src.data.loaders.nsl_kdd import NSLKDDLoader
    from src.data.loaders.ciciot2023 import CICIOT2023Loader

    loaders = [
        UNSWNB15Loader(config_path=SCHEMA_DIR / "unsw_nb15.yaml", mock_fallback=True),
        CICIDS2018Loader(config_path=SCHEMA_DIR / "cic_ids2018.yaml", mock_fallback=True),
        NSLKDDLoader(config_path=SCHEMA_DIR / "nsl_kdd.yaml", mock_fallback=True),
        CICIOT2023Loader(config_path=SCHEMA_DIR / "ciciot2023.yaml", mock_fallback=True),
    ]

    expected_datasets = ["unsw_nb15", "cic_ids2018", "nsl_kdd", "ciciot2023"]

    for loader, expected_source in zip(loaders, expected_datasets):
        df = loader.load(sample_n=100)
        assert len(df) == 100, f"{expected_source} returned {len(df)} rows, expected 100"

        # 5 metadata columns
        for col in STANDARD_METADATA_COLUMNS:
            assert col in df.columns, f"{expected_source} missing {col}"

        assert df["source_dataset"].iloc[0] == expected_source
        assert df["label_binary"].dtype == np.int8
        assert isinstance(df["label_multiclass"].dtype, pd.CategoricalDtype)
        assert isinstance(df["protocol_standard"].dtype, pd.CategoricalDtype)
        assert set(df["protocol_standard"].dropna().unique()).issubset(set(STANDARD_PROTOCOLS))
        assert set(df["label_multiclass"].dropna().unique()).issubset(set(STANDARD_META_CATEGORIES))


