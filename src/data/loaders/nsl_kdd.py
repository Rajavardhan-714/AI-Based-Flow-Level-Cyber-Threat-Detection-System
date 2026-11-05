"""
NSL-KDD dataset loader.

Implements headerless text parsing with schema column assignment,
trailing period stripping from class labels, and protocol mapping.
"""

import logging
from pathlib import Path
from typing import Any
import pandas as pd

from src.data.loaders.base import BaseDatasetLoader
from tests.fixtures.synthetic_datasets import generate_mock_nsl_kdd

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path("configs/dataset_schemas/nsl_kdd.yaml")
DEFAULT_DATA_DIR = Path("data/raw/nsl_kdd")


class NSLKDDLoader(BaseDatasetLoader):
    """
    Dataset loader for NSL-KDD benchmark.

    Loads 43 connection features from headerless text files, assigns schema column names,
    harmonizes 39 attack classes into cyber meta-categories, and normalizes protocols.
    """

    def __init__(
        self,
        data_dir: str | Path = DEFAULT_DATA_DIR,
        config_path: str | Path = DEFAULT_CONFIG_PATH,
        mock_fallback: bool = True,
    ) -> None:
        """
        Initialize NSL-KDD loader.

        Args:
            data_dir: Directory containing raw KDDTrain+.txt and KDDTest+.txt files.
            config_path: Path to nsl_kdd.yaml schema specification.
            mock_fallback: If True, falls back to synthetic mock data when raw files are missing.
        """
        super().__init__(data_dir=data_dir, config_path=config_path, mock_fallback=mock_fallback)
        self.column_names: list[str] = list(self.schema_config.get("features", {}).keys())

    def _locate_files(self) -> list[Path]:
        """Locate NSL-KDD raw data files across candidate paths."""
        if Path(self.data_dir) != Path(DEFAULT_DATA_DIR):
            candidates = [Path(self.data_dir)]
        else:
            candidates = [
                Path(self.data_dir),
                Path("data/raw/nsl_kdd"),
                Path("Data Sets/NSL-KDD"),
                Path("data/raw/NSL-KDD"),
            ]

        for directory in candidates:
            if directory.exists() and directory.is_dir():
                txt_files = sorted(directory.glob("KDD*.txt"))
                if not txt_files:
                    txt_files = sorted(directory.glob("*.txt"))
                if txt_files:
                    return txt_files
                csv_files = sorted(directory.glob("*.csv"))
                if csv_files:
                    return csv_files
        return []

    def load_raw(self, sample_n: int | None = None) -> pd.DataFrame:
        """
        Load raw NSL-KDD connection records from headerless text files or mock generator.

        Args:
            sample_n: Optional row limit for loading.

        Returns:
            pd.DataFrame: Raw NSL-KDD records with 43 assigned feature names.
        """
        files = self._locate_files()

        if not files:
            if self.mock_fallback:
                logger.info("Raw NSL-KDD files not found. Using synthetic mock fallback.")
                n_rows = sample_n if (sample_n is not None and sample_n > 0) else 200
                return generate_mock_nsl_kdd(n_rows=n_rows)
            raise FileNotFoundError(
                f"NSL-KDD dataset files not found in {self.data_dir} or fallback paths."
            )

        dfs: list[pd.DataFrame] = []
        for file in files:
            logger.info(f"Loading NSL-KDD headerless file: {file}")
            # NSL-KDD raw files are comma-delimited without a header row
            df = pd.read_csv(
                file,
                header=None,
                names=self.column_names,
                low_memory=False,
            )
            # Clean trailing period from class label if present (e.g. 'normal.' -> 'normal')
            if "class" in df.columns:
                df["class"] = df["class"].astype(str).str.strip().str.rstrip(".")

            dfs.append(df)

        if not dfs:
            if self.mock_fallback:
                return generate_mock_nsl_kdd(n_rows=sample_n or 200)
            raise FileNotFoundError(f"Failed to load valid records from {files}")

        combined = pd.concat(dfs, ignore_index=True)
        return combined

    def _map_protocol(self, df: pd.DataFrame) -> pd.Series:
        """
        Map NSL-KDD 'protocol_type' to standard protocol category.

        Maps:
        - 'tcp' -> 'TCP'
        - 'udp' -> 'UDP'
        - 'icmp' -> 'ICMP'
        - all others -> 'OTHER'
        """
        if "protocol_type" not in df.columns:
            return pd.Series(["OTHER"] * len(df), index=df.index)

        proto_clean = df["protocol_type"].astype(str).str.strip().str.lower()
        mapping = {
            "tcp": "TCP",
            "udp": "UDP",
            "icmp": "ICMP",
        }
        return proto_clean.map(lambda p: mapping.get(p, "OTHER"))
