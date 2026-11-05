"""
Tests for declarative dataset YAML schema specifications and synthetic test fixtures.

Validates:
- Syntactic and structural validity of YAML schemas in configs/dataset_schemas/
- Target metadata and attack label mapping to the 8 standard cyber threat meta-categories
- Feature list completeness and data type documentation
- Conformance of synthetic mock fixtures to schema specifications
"""

import sys
from pathlib import Path

# Ensure workspace root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
import yaml

from tests.fixtures.synthetic_datasets import (
    generate_mock_ciciot2023,
    generate_mock_cic_ids2018,
    generate_mock_dataset,
    generate_mock_nsl_kdd,
    generate_mock_unsw_nb15,
    save_mock_dataset_to_disk,
)

CANONICAL_META_CATEGORIES = {
    "Benign",
    "DoS_DDoS",
    "Recon_Probe",
    "Brute_Force",
    "Exploit_Infiltration",
    "Botnet",
    "Web_Attack",
    "Other_Attack",
}

SCHEMA_DIR = Path("configs/dataset_schemas")


def test_unsw_nb15_schema():
    """Verify UNSW-NB15 schema YAML contract and mock fixture conformance."""
    schema_path = SCHEMA_DIR / "unsw_nb15.yaml"
    assert schema_path.exists(), f"Schema file not found at {schema_path}"

    with open(schema_path, "r", encoding="utf-8") as f:
        schema = yaml.safe_load(f)

    assert isinstance(schema, dict), "Parsed schema must be a dictionary"

    # Mandatory top-level keys
    required_keys = {
        "dataset_name",
        "source_identifier",
        "description",
        "raw_file_format",
        "target_metadata",
        "features",
        "known_feature_gaps",
    }
    assert required_keys.issubset(schema.keys()), f"Missing keys: {required_keys - set(schema.keys())}"

    assert schema["dataset_name"] == "UNSW-NB15"
    assert schema["source_identifier"] == "unsw_nb15"
    assert schema["raw_file_format"] == "parquet"

    # Target metadata assertions
    target_meta = schema["target_metadata"]
    assert target_meta["raw_label_column"] == "attack_cat"
    assert target_meta["binary_label_column"] == "label"
    assert target_meta["protocol_column"] == "proto"

    # Attack mapping coverage
    attack_map = target_meta["attack_mapping"]
    expected_cats = {
        "Normal",
        "Generic",
        "Exploits",
        "Fuzzers",
        "DoS",
        "Reconnaissance",
        "Analysis",
        "Backdoor",
        "Shellcode",
        "Worms",
    }
    assert set(attack_map.keys()) == expected_cats, f"Attack map keys mismatch: {set(attack_map.keys()) ^ expected_cats}"

    for cat, mapping in attack_map.items():
        assert "binary" in mapping, f"Missing binary label in mapping for {cat}"
        assert mapping["binary"] in (0, 1), f"Binary label for {cat} must be 0 or 1, got {mapping['binary']}"
        assert "meta_category" in mapping, f"Missing meta_category for {cat}"
        assert (
            mapping["meta_category"] in CANONICAL_META_CATEGORIES
        ), f"Invalid meta_category {mapping['meta_category']} for {cat}"

    # Verify Normal maps to Benign and binary 0
    assert attack_map["Normal"]["binary"] == 0
    assert attack_map["Normal"]["meta_category"] == "Benign"

    # Features: exactly 36 features
    features = schema["features"]
    assert len(features) == 36, f"Expected 36 features in UNSW-NB15, found {len(features)}"

    # Mock generator verification
    mock_df = generate_mock_unsw_nb15(n_rows=100)
    assert len(mock_df) == 100
    assert set(mock_df.columns) == set(features.keys())
    assert all(cat in attack_map for cat in mock_df["attack_cat"].unique())
    assert set(mock_df["label"].unique()).issubset({0, 1})


def test_schema_files_exist():
    """Verify all 4 target dataset YAML schemas exist and satisfy schema contracts."""
    expected_schemas = {
        "unsw_nb15.yaml": {"name": "UNSW-NB15", "features_count": 36, "raw_label": "attack_cat"},
        "cic_ids2018.yaml": {"name": "CSE-CIC-IDS2018", "features_count": 80, "raw_label": "Label"},
        "nsl_kdd.yaml": {"name": "NSL-KDD", "features_count": 43, "raw_label": "class"},
        "ciciot2023.yaml": {"name": "CIC-IoT-2023", "features_count": 47, "raw_label": "label"},
    }

    for filename, meta in expected_schemas.items():
        path = SCHEMA_DIR / filename
        assert path.exists(), f"Expected schema file {filename} not found in {SCHEMA_DIR}"

        with open(path, "r", encoding="utf-8") as f:
            schema = yaml.safe_load(f)

        assert isinstance(schema, dict), f"{filename} did not parse into a dictionary"
        assert schema["dataset_name"] == meta["name"]
        assert len(schema["features"]) == meta["features_count"], (
            f"{filename} expected {meta['features_count']} features, got {len(schema['features'])}"
        )
        assert schema["target_metadata"]["raw_label_column"] == meta["raw_label"], (
            f"{filename} expected raw_label_column '{meta['raw_label']}', got '{schema['target_metadata']['raw_label_column']}'"
        )

        attack_map = schema["target_metadata"]["attack_mapping"]
        assert len(attack_map) > 0, f"{filename} attack_mapping must not be empty"

        for label_name, mapping in attack_map.items():
            assert "binary" in mapping, f"{filename}: Missing binary mapping for {label_name}"
            assert mapping["binary"] in (0, 1), f"{filename}: binary mapping for {label_name} must be 0 or 1"
            assert "meta_category" in mapping, f"{filename}: Missing meta_category for {label_name}"
            assert mapping["meta_category"] in CANONICAL_META_CATEGORIES, (
                f"{filename}: meta_category '{mapping['meta_category']}' for {label_name} not in {CANONICAL_META_CATEGORIES}"
            )


def test_all_schema_yaml_validity():
    """Verify that all 4 YAML schemas contain all required metadata keys."""
    required_keys = {
        "dataset_name",
        "source_identifier",
        "description",
        "raw_file_format",
        "target_metadata",
        "features",
        "known_feature_gaps",
    }
    schema_files = ["unsw_nb15.yaml", "cic_ids2018.yaml", "nsl_kdd.yaml", "ciciot2023.yaml"]
    for sf in schema_files:
        path = SCHEMA_DIR / sf
        assert path.exists()
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        assert required_keys.issubset(data.keys()), f"{sf} missing top-level keys: {required_keys - set(data.keys())}"


def test_attack_mapping_meta_categories():
    """Verify that every attack category across all 4 schemas maps to the 8 standard meta-categories."""
    schema_files = ["unsw_nb15.yaml", "cic_ids2018.yaml", "nsl_kdd.yaml", "ciciot2023.yaml"]
    encountered_categories = set()

    for sf in schema_files:
        with open(SCHEMA_DIR / sf, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        attack_map = data["target_metadata"]["attack_mapping"]
        for cat, mapping in attack_map.items():
            meta = mapping["meta_category"]
            assert meta in CANONICAL_META_CATEGORIES, f"{sf} {cat} mapped to invalid {meta}"
            assert mapping["binary"] in (0, 1)
            encountered_categories.add(meta)

    # Across all 4 datasets, all 8 canonical meta-categories must be represented
    assert CANONICAL_META_CATEGORIES.issubset(encountered_categories), (
        f"Missing canonical meta-categories across datasets: {CANONICAL_META_CATEGORIES - encountered_categories}"
    )


def test_mock_fixtures_generate_conforming_frames():
    """Verify that synthetic mock generators create valid DataFrames with matching schema columns."""
    dataset_names = ["unsw_nb15", "cic_ids2018", "nsl_kdd", "ciciot2023"]

    for name in dataset_names:
        with open(SCHEMA_DIR / f"{name}.yaml", "r", encoding="utf-8") as f:
            schema = yaml.safe_load(f)
        expected_cols = list(schema["features"].keys())

        df = generate_mock_dataset(name, n_rows=50)
        assert len(df) == 50, f"{name}: expected 50 rows, got {len(df)}"
        assert list(df.columns) == expected_cols, (
            f"{name}: columns mismatch. Diff: {set(expected_cols) ^ set(df.columns)}"
        )
        assert not df.empty


def test_mock_fixture_file_persistence(tmp_path: Path):
    """Verify that save_mock_dataset_to_disk writes mock files in the expected format."""
    dataset_names = ["unsw_nb15", "cic_ids2018", "nsl_kdd", "ciciot2023"]

    for name in dataset_names:
        ds_dir = tmp_path / name
        ds_dir.mkdir(parents=True, exist_ok=True)
        created_files = save_mock_dataset_to_disk(name, ds_dir, n_rows=30)
        assert len(created_files) > 0, f"No files created for {name}"
        for f in created_files:
            assert f.exists(), f"Created file {f} does not exist"
            assert f.stat().st_size > 0, f"File {f} is empty"


