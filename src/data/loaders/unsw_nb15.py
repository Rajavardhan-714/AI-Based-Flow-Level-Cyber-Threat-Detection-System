"""
UNSW-NB15 dataset loader.

Implements loading from local Parquet/CSV files or fallback to synthetic mock data,
standardizing metadata (5 columns) and protocol mapping while preserving raw features.
"""

import logging
from pathlib import Path
from typing import Any
import pandas as pd

from src.data.loaders.base import BaseDatasetLoader
from tests.fixtures.synthetic_datasets import generate_mock_unsw_nb15

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path("configs/dataset_schemas/unsw_nb15.yaml")
DEFAULT_DATA_DIR = Path("Data Sets/UNSW-NB15")


class UNSWNB15Loader(BaseDatasetLoader):
    """
    Dataset loader for UNSW-NB15 network intrusion dataset.

    Preserves 36 raw features, normalizes protocols to TCP/UDP/ICMP/OTHER,
    and maps 10 attack categories into 8 cyber threat meta-categories.
    """

    def __init__(
        self,
        data_dir: str | Path = DEFAULT_DATA_DIR,
        config_path: str | Path = DEFAULT_CONFIG_PATH,
        mock_fallback: bool = True,
    ) -> None:
        """
        Initialize UNSW-NB15 loader.

        Args:
            data_dir: Directory containing raw parquet/csv files.
            config_path: Path to unsw_nb15.yaml schema specification.
            mock_fallback: If True, falls back to synthetic mock data when raw files are missing.
        """
        super().__init__(data_dir=data_dir, config_path=config_path, mock_fallback=mock_fallback)

    def _locate_files(self) -> list[Path]:
        """Locate UNSW-NB15 raw data files across candidate paths."""
        if Path(self.data_dir) != Path(DEFAULT_DATA_DIR):
            candidates = [Path(self.data_dir)]
        else:
            candidates = [
                Path(self.data_dir),
                Path("Data Sets/UNSW-NB15"),
                Path("data/raw/UNSW-NB15"),
                Path("data/raw"),
            ]

        for directory in candidates:
            if directory.exists() and directory.is_dir():
                parquets = sorted(directory.glob("UNSW_NB15_*.parquet"))
                if not parquets:
                    parquets = sorted(directory.glob("*.parquet"))
                if parquets:
                    return parquets
                csvs = sorted(directory.glob("UNSW_NB15_*.csv"))
                if not csvs:
                    csvs = sorted(directory.glob("*.csv"))
                if csvs:
                    return csvs
        return []

    def load_raw(self, sample_n: int | None = None) -> pd.DataFrame:
        """
        Load raw UNSW-NB15 DataFrame from disk or synthetic mock generator.

        Args:
            sample_n: Optional row limit for loading.

        Returns:
            pd.DataFrame: Raw UNSW-NB15 records with original feature names.
        """
        files = self._locate_files()

        if not files:
            if self.mock_fallback:
                logger.info("Raw UNSW-NB15 files not found. Using synthetic mock fallback.")
                n_rows = sample_n if (sample_n is not None and sample_n > 0) else 200
                return generate_mock_unsw_nb15(n_rows=n_rows)
            raise FileNotFoundError(
                f"UNSW-NB15 dataset files not found in {self.data_dir} or fallback paths."
            )

        dfs: list[pd.DataFrame] = []
        for file in files:
            logger.info(f"Loading UNSW-NB15 file: {file}")
            if file.suffix == ".parquet":
                dfs.append(pd.read_parquet(file))
            elif file.suffix == ".csv":
                dfs.append(pd.read_csv(file))

        if not dfs:
            if self.mock_fallback:
                return generate_mock_unsw_nb15(n_rows=sample_n or 200)
            raise FileNotFoundError(f"Failed to read any data from {files}")

        combined = pd.concat(dfs, ignore_index=True)
        return combined

    def _map_protocol(self, df: pd.DataFrame) -> pd.Series:
        """
        Map UNSW-NB15 'proto' feature to standard protocol category.

        Maps:
        - 'tcp' -> 'TCP'
        - 'udp' -> 'UDP'
        - 'icmp' -> 'ICMP'
        - all others -> 'OTHER'
        """
        if "proto" not in df.columns:
            return pd.Series(["OTHER"] * len(df), index=df.index)

        proto_clean = df["proto"].astype(str).str.strip().str.lower()
        mapping = {
            "tcp": "TCP",
            "udp": "UDP",
            "icmp": "ICMP",
        }
        return proto_clean.map(lambda p: mapping.get(p, "OTHER"))
