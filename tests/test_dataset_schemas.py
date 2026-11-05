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

from tests.fixtures.synthetic_datasets import generate_mock_unsw_nb15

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

