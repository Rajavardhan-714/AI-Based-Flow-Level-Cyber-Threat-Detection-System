"""
Base abstract dataset loader with metadata standardization and stratified subsampling.

Implements architectural decisions:
- D-02: Preserves all original features while attaching 5 standard metadata columns.
- D-03: Attack-preserving stratified subsampling with minority class protection floors.
- D-04: Declarative schema-driven mapping via configs/dataset_schemas/*.yaml.
- D-06: Harmonization of raw attack classes into 8 cyber threat meta-categories.
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd
import yaml

STANDARD_META_CATEGORIES: list[str] = [
    "Benign",
    "DoS_DDoS",
    "Recon_Probe",
    "Brute_Force",
    "Exploit_Infiltration",
    "Botnet",
    "Web_Attack",
    "Other_Attack",
]

STANDARD_PROTOCOLS: list[str] = [
    "TCP",
    "UDP",
    "ICMP",
    "OTHER",
]

STANDARD_METADATA_COLUMNS: list[str] = [
    "label_raw",
    "label_binary",
    "label_multiclass",
    "protocol_standard",
    "source_dataset",
]


class BaseDatasetLoader(ABC):
    """
    Abstract base class for network intrusion detection dataset loaders.

    Provides declarative YAML schema binding, standard 5-column metadata appending,
    memory-efficient numeric downcasting, and attack-preserving stratified subsampling.
    """

    def __init__(
        self,
        data_dir: str | Path,
        config_path: str | Path,
        mock_fallback: bool = True,
    ) -> None:
        """
        Initialize the dataset loader.

        Args:
            data_dir: Directory containing raw dataset files.
            config_path: Path to declarative YAML schema file.
            mock_fallback: If True, falls back to synthetic mock data when raw files are missing.
        """
        self.data_dir = Path(data_dir)
        self.config_path = Path(config_path)
        self.mock_fallback = mock_fallback
        self.schema_config: dict[str, Any] = self._load_schema()

    def _load_schema(self) -> dict[str, Any]:
        """Load and parse the declarative YAML schema configuration."""
        if not self.config_path.exists():
            raise FileNotFoundError(f"Schema configuration not found at {self.config_path}")
        with open(self.config_path, "r", encoding="utf-8") as f:
            schema = yaml.safe_load(f)
        if not isinstance(schema, dict):
            raise ValueError(f"Invalid schema format in {self.config_path}: expected dictionary")
        return schema

    @abstractmethod
    def load_raw(self, sample_n: int | None = None) -> pd.DataFrame:
        """
        Load raw dataset records into a DataFrame.

        Must be implemented by concrete loaders to handle dataset-specific file structures
        (e.g., Parquet, multi-file CSV, headerless text).

        Args:
            sample_n: Optional row limit or subsample target during raw loading.

        Returns:
            pd.DataFrame: Loaded raw dataset with original columns.
        """
        pass

    @abstractmethod
    def _map_protocol(self, df: pd.DataFrame) -> pd.Series:
        """
        Map dataset-specific protocol column(s) to canonical protocol strings.

        Must return a Series with values in {'TCP', 'UDP', 'ICMP', 'OTHER'}.

        Args:
            df: Input DataFrame with raw protocol features.

        Returns:
            pd.Series: Normalized protocol strings.
        """
        pass

    def standardize_metadata(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Append 5 standard metadata columns while strictly preserving all original raw features.

        Standard metadata columns added:
        - label_raw (str): Raw string label from dataset.
        - label_binary (int8): 0 (Benign) or 1 (Attack).
        - label_multiclass (category): One of the 8 canonical cyber meta-categories.
        - protocol_standard (category): One of 'TCP', 'UDP', 'ICMP', or 'OTHER'.
        - source_dataset (str): Standardized dataset identifier (e.g., 'unsw_nb15').

        Args:
            df: Input DataFrame containing raw dataset features.

        Returns:
            pd.DataFrame: Copy of DataFrame containing all original features plus 5 metadata columns.
        """
        df = df.copy()
        target_meta = self.schema_config.get("target_metadata", {})
        raw_label_col = target_meta.get("raw_label_column")

        if not raw_label_col or raw_label_col not in df.columns:
            raise KeyError(
                f"Raw label column '{raw_label_col}' specified in schema not found in DataFrame columns: {list(df.columns)}"
            )

        attack_mapping = target_meta.get("attack_mapping", {})

        # 1. label_raw: string representation of raw attack label
        raw_series = df[raw_label_col].astype(str)
        df["label_raw"] = raw_series

        # 2. Map binary (0 / 1) and multiclass (8 canonical categories)
        def map_binary(label_str: str) -> int:
            clean = label_str.strip().rstrip(".")
            if label_str in attack_mapping:
                return int(attack_mapping[label_str].get("binary", 1))
            if clean in attack_mapping:
                return int(attack_mapping[clean].get("binary", 1))
            if clean.lower() in ("benign", "normal", "benigntraffic"):
                return 0
            return 1

        def map_multiclass(label_str: str) -> str:
            clean = label_str.strip().rstrip(".")
            if label_str in attack_mapping:
                return str(attack_mapping[label_str].get("meta_category", "Other_Attack"))
            if clean in attack_mapping:
                return str(attack_mapping[clean].get("meta_category", "Other_Attack"))
            if clean.lower() in ("benign", "normal", "benigntraffic"):
                return "Benign"
            return "Other_Attack"

        df["label_binary"] = raw_series.map(map_binary).astype(np.int8)

        meta_series = raw_series.map(map_multiclass)
        df["label_multiclass"] = pd.Categorical(
            meta_series,
            categories=STANDARD_META_CATEGORIES,
            ordered=False,
        )

        # 3. protocol_standard
        proto_series = self._map_protocol(df).astype(str).str.upper()
        # Coerce any unexpected protocol strings to OTHER
        proto_series = proto_series.map(
            lambda p: p if p in ("TCP", "UDP", "ICMP") else "OTHER"
        )
        df["protocol_standard"] = pd.Categorical(
            proto_series,
            categories=STANDARD_PROTOCOLS,
            ordered=False,
        )

        # 4. source_dataset
        df["source_dataset"] = str(self.schema_config.get("source_identifier", "unknown"))

        return df

    def downcast_numeric_types(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Downcast float64 to float32 and int64 to int32 to bound memory footprint.

        Preserves existing float32, int32, int16, int8, and category types.

        Args:
            df: DataFrame to downcast.

        Returns:
            pd.DataFrame: Copy with downcasted numeric types.
        """
        df = df.copy()
        for col in df.columns:
            dtype = df[col].dtype
            if dtype == np.float64 or dtype == "float64":
                df[col] = df[col].astype(np.float32)
            elif dtype == np.int64 or dtype == "int64":
                df[col] = df[col].astype(np.int32)
        return df

    def subsample_stratified(
        self,
        df: pd.DataFrame,
        sample_n: int,
        random_state: int = 42,
    ) -> pd.DataFrame:
        """
        Perform attack-preserving stratified subsampling with minority class protection floors.

        Adheres to decision D-03:
        - If len(df) <= sample_n, returns df unmodified.
        - Preserves 100% of samples for rare minority classes (< 100 samples).
        - Enforces a minimum protection floor of min(50, class_count) for other classes.
        - Proportionately samples remaining classes to reach approximately sample_n rows.

        Args:
            df: Standardized DataFrame containing 'label_multiclass'.
            sample_n: Target number of rows to sample.
            random_state: Random seed for deterministic reproducibility.

        Returns:
            pd.DataFrame: Subsampled DataFrame preserving rare classes.
        """
        if sample_n is None or len(df) <= sample_n:
            return df.copy()

        strat_col = "label_multiclass" if "label_multiclass" in df.columns else "label_raw"
        if strat_col not in df.columns:
            strat_col = df.columns[-1]

        counts = df[strat_col].value_counts()
        minority_classes = counts[counts < 100].index.tolist()
        majority_classes = counts[counts >= 100].index.tolist()

        sampled_indices: list[Any] = []

        # Retain 100% of minority class records (< 100 records)
        for c in minority_classes:
            c_indices = df[df[strat_col] == c].index.tolist()
            sampled_indices.extend(c_indices)

        minority_total = len(sampled_indices)
        remaining_quota = sample_n - minority_total

        if remaining_quota <= 0 or not majority_classes:
            # If minority classes alone meet/exceed sample_n, return minority subset
            selected = sampled_indices[:sample_n] if remaining_quota <= 0 else sampled_indices
            return (
                df.loc[selected]
                .sample(frac=1.0, random_state=random_state)
                .reset_index(drop=True)
            )

        total_maj = sum(counts[c] for c in majority_classes)
        quotas: dict[Any, int] = {}

        # If remaining_quota is smaller than len(majority_classes) * 50, scale down min_floor
        max_floor = 50
        if remaining_quota < len(majority_classes) * max_floor:
            max_floor = max(1, remaining_quota // len(majority_classes))

        for c in majority_classes:
            raw_quota = int(round(remaining_quota * (counts[c] / total_maj)))
            min_floor = min(max_floor, int(counts[c]))
            quota = max(min_floor, raw_quota)
            quotas[c] = min(quota, int(counts[c]))

        # Reconcile quotas to sum to remaining_quota
        diff = sum(quotas.values()) - remaining_quota
        if diff > 0:
            # Need to reduce quota from largest classes
            sorted_classes = sorted(majority_classes, key=lambda k: quotas[k], reverse=True)
            for c in sorted_classes:
                can_reduce = quotas[c] - 1
                reduction = min(diff, max(0, can_reduce))
                quotas[c] -= reduction
                diff -= reduction
                if diff <= 0:
                    break
        elif diff < 0:
            # Need to increase quota for classes with spare capacity
            add_needed = -diff
            sorted_classes = sorted(
                majority_classes, key=lambda k: (int(counts[k]) - quotas[k]), reverse=True
            )
            for c in sorted_classes:
                can_add = int(counts[c]) - quotas[c]
                addition = min(add_needed, max(0, can_add))
                quotas[c] += addition
                add_needed -= addition
                if add_needed <= 0:
                    break

        rng = np.random.default_rng(random_state)
        for c in majority_classes:
            c_indices = df[df[strat_col] == c].index.to_numpy()
            chosen = rng.choice(c_indices, size=quotas[c], replace=False)
            sampled_indices.extend(chosen)

        sampled_df = (
            df.loc[sampled_indices]
            .sample(frac=1.0, random_state=random_state)
            .reset_index(drop=True)
        )
        return sampled_df

    def load(self, sample_n: int | None = None) -> pd.DataFrame:
        """
        Execute full ingestion pipeline: load raw -> downcast -> standardize -> subsample.

        Args:
            sample_n: Optional row limit.

        Returns:
            pd.DataFrame: Fully standardized DataFrame.
        """
        df = self.load_raw(sample_n=sample_n)
        df = self.downcast_numeric_types(df)
        df = self.standardize_metadata(df)
        if sample_n is not None and len(df) > sample_n:
            df = self.subsample_stratified(df, sample_n=sample_n)
        return df
