"""
Unit tests for declarative semantic feature alignment YAML contracts.

Validates:
- All 4 alignment schemas exist under configs/feature_alignments/.
- Alignment mappings expand beyond the 11 raw overlapping features.
- Mapped target features strictly belong to the reference CIC-IDS2017 77-feature ontology.
- Tiers are declared accurately (direct, derived, proxy, unmappable).
- Minimum coverage thresholds are satisfied per decision D-05:
  * CIC-IDS2018: >= 90% (>= 70 features)
  * CICIOT2023: >= 40% (>= 31 features)
  * UNSW-NB15: >= 35% (>= 27 features)
  * NSL-KDD: >= 25% (>= 19 features)
"""

from pathlib import Path
import pytest
import yaml

ALIGNMENT_DIR = Path(__file__).resolve().parent.parent / "configs" / "feature_alignments"
SCHEMA_DIR = Path(__file__).resolve().parent.parent / "configs" / "dataset_schemas"

# Canonical 77-feature reference list for CIC-IDS2017
CIC_IDS2017_REFERENCE_FEATURES: set[str] = {
    "Destination Port", "Flow Duration", "Total Fwd Packets", "Total Backward Packets",
    "Fwd Packets Length Total", "Bwd Packets Length Total", "Fwd Packet Length Max",
    "Fwd Packet Length Min", "Fwd Packet Length Mean", "Fwd Packet Length Std",
    "Bwd Packet Length Max", "Bwd Packet Length Min", "Bwd Packet Length Mean",
    "Bwd Packet Length Std", "Flow Bytes/s", "Flow Packets/s", "Flow IAT Mean",
    "Flow IAT Std", "Flow IAT Max", "Flow IAT Min", "Fwd IAT Total", "Fwd IAT Mean",
    "Fwd IAT Std", "Fwd IAT Max", "Fwd IAT Min", "Bwd IAT Total", "Bwd IAT Mean",
    "Bwd IAT Std", "Bwd IAT Max", "Bwd IAT Min", "Fwd PSH Flags", "Bwd PSH Flags",
    "Fwd URG Flags", "Bwd URG Flags", "Fwd Header Length", "Bwd Header Length",
    "Fwd Packets/s", "Bwd Packets/s", "Min Packet Length", "Max Packet Length",
    "Packet Length Mean", "Packet Length Std", "Packet Length Variance", "FIN Flag Count",
    "SYN Flag Count", "RST Flag Count", "PSH Flag Count", "ACK Flag Count",
    "URG Flag Count", "CWE Flag Count", "ECE Flag Count", "Down/Up Ratio",
    "Average Packet Size", "Avg Fwd Segment Size", "Avg Bwd Segment Size",
    "Fwd Avg Bytes/Bulk", "Fwd Avg Packets/Bulk", "Fwd Avg Bulk Rate",
    "Bwd Avg Bytes/Bulk", "Bwd Avg Packets/Bulk", "Bwd Avg Bulk Rate",
    "Subflow Fwd Packets", "Subflow Fwd Bytes", "Subflow Bwd Packets",
    "Subflow Bwd Bytes", "Init_Win_bytes_forward", "Init_Win_bytes_backward",
    "act_data_pkt_fwd", "min_seg_size_forward", "Active Mean", "Active Std",
    "Active Max", "Active Min", "Idle Mean", "Idle Std", "Idle Max", "Idle Min"
}

VALID_TIERS = {"direct", "derived", "proxy", "unmappable"}


def _load_alignment(name: str) -> dict:
    path = ALIGNMENT_DIR / f"{name}.yaml"
    assert path.exists(), f"Alignment file not found: {path}"
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    assert isinstance(data, dict), f"YAML did not parse as dict: {path}"
    return data


class TestFeatureAlignmentSchemas:
    """Test suite for feature alignment YAML specifications."""

    def test_unsw_alignment_schema(self) -> None:
        """Verify UNSW-NB15 alignment contract structure and contents."""
        data = _load_alignment("unsw_nb15")
        assert data["target_dataset"] == "CIC-IDS2017"
        assert data["source_dataset"] == "unsw_nb15"
        mappings = data.get("mappings", {})
        assert len(mappings) >= 25, f"Expected >= 25 mappings, found {len(mappings)}"

        # Check key semantic derived/proxy features
        assert "Flow Duration" in mappings
        assert "SYN Flag Count" in mappings
        assert "FIN Flag Count" in mappings
        assert "RST Flag Count" in mappings
        assert "ACK Flag Count" in mappings
        assert "Flow IAT Mean" in mappings
        assert "Flow IAT Std" in mappings

    @pytest.mark.parametrize("dataset_name", ["unsw_nb15", "cic_ids2018", "nsl_kdd", "ciciot2023"])
    def test_all_alignment_schemas_parse(self, dataset_name: str) -> None:
        """Assert that all 4 alignment YAML contracts exist and parse cleanly."""
        data = _load_alignment(dataset_name)
        assert data["target_dataset"] == "CIC-IDS2017"
        assert "mappings" in data
        assert len(data["mappings"]) > 0

    @pytest.mark.parametrize(
        "dataset_name,min_coverage_ratio",
        [
            ("cic_ids2018", 0.90),
            ("ciciot2023", 0.40),
            ("unsw_nb15", 0.35),
            ("nsl_kdd", 0.25),
        ],
    )
    def test_coverage_thresholds(self, dataset_name: str, min_coverage_ratio: float) -> None:
        """
        Validate decision D-05 coverage thresholds:
        - CIC-IDS2018: >= 90% (>= 70 / 77 features)
        - CICIOT2023: >= 40% (>= 31 / 77 features)
        - UNSW-NB15: >= 35% (>= 27 / 77 features)
        - NSL-KDD: >= 25% (>= 19 / 77 features)
        """
        data = _load_alignment(dataset_name)
        mappings = data.get("mappings", {})
        mapped_count = len(mappings)
        coverage_ratio = mapped_count / 77.0

        assert coverage_ratio >= min_coverage_ratio, (
            f"{dataset_name} coverage ratio {coverage_ratio:.3f} ({mapped_count}/77) "
            f"below target threshold of {min_coverage_ratio:.2f}"
        )

    @pytest.mark.parametrize("dataset_name", ["unsw_nb15", "cic_ids2018", "nsl_kdd", "ciciot2023"])
    def test_target_features_are_valid_cic_features(self, dataset_name: str) -> None:
        """Verify that every target feature key belongs to reference CIC-IDS2017 ontology."""
        data = _load_alignment(dataset_name)
        mappings = data.get("mappings", {})
        for target_feat in mappings:
            assert target_feat in CIC_IDS2017_REFERENCE_FEATURES, (
                f"Invalid target feature '{target_feat}' in {dataset_name}.yaml "
                f"not found in CIC-IDS2017 77-feature reference list."
            )

    @pytest.mark.parametrize("dataset_name", ["unsw_nb15", "cic_ids2018", "nsl_kdd", "ciciot2023"])
    def test_tier_declarations(self, dataset_name: str) -> None:
        """Ensure every mapping declares a valid tier."""
        data = _load_alignment(dataset_name)
        mappings = data.get("mappings", {})
        for target_feat, rule in mappings.items():
            tier = rule.get("tier")
            assert tier in VALID_TIERS, (
                f"Feature '{target_feat}' in {dataset_name}.yaml has invalid tier: '{tier}'"
            )
            if tier == "direct":
                assert "source_col" in rule, f"Direct mapping '{target_feat}' missing source_col"
            elif tier == "derived":
                assert "formula" in rule, f"Derived mapping '{target_feat}' missing formula"
            elif tier == "proxy":
                assert "proxy_rule" in rule, f"Proxy mapping '{target_feat}' missing proxy_rule"

