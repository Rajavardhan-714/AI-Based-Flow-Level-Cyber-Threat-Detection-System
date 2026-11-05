"""
CSE-CIC-IDS2018 dataset loader.

Implements streaming chunked CSV ingestion with sanitization:
- Drops embedded duplicate header lines mid-file (Label == 'Label').
- Strips whitespace from column names and string fields.
- Replaces non-numeric 'Infinity' and '-Infinity' tokens with NaN via pd.to_numeric(errors='coerce').
- Standardizes 'Infilteration' label typo to 'Infiltration'.
- Normalizes IANA protocol numbers (6->TCP, 17->UDP, 1->ICMP) to standard protocol categories.
"""

import logging
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd

from src.data.loaders.base import BaseDatasetLoader
from tests.fixtures.synthetic_datasets import generate_mock_cic_ids2018

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path("configs/dataset_schemas/cic_ids2018.yaml")
DEFAULT_DATA_DIR = Path("data/raw/cic_ids2018")
CHUNK_SIZE = 50_000


class CICIDS2018Loader(BaseDatasetLoader):
    """
    Dataset loader for CSE-CIC-IDS2018 AWS benchmark.

    Streams and sanitizes 80 raw flow features across multi-day CSV/Parquet captures,
    corrects CSV quirks, and harmonizes attack labels into cyber meta-categories.
    """

    def __init__(
        self,
        data_dir: str | Path = DEFAULT_DATA_DIR,
        config_path: str | Path = DEFAULT_CONFIG_PATH,
        mock_fallback: bool = True,
        chunksize: int = CHUNK_SIZE,
    ) -> None:
        """
        Initialize CSE-CIC-IDS2018 loader.

        Args:
            data_dir: Directory containing raw CSV or Parquet files.
            config_path: Path to cic_ids2018.yaml schema specification.
            mock_fallback: If True, falls back to synthetic mock data when raw files are missing.
            chunksize: Chunk size for streaming CSV ingestion.
        """
        super().__init__(data_dir=data_dir, config_path=config_path, mock_fallback=mock_fallback)
        self.chunksize = chunksize

    def _locate_files(self) -> list[Path]:
        """Locate CSV or Parquet files in data_dir or candidate fallback directories."""
        if Path(self.data_dir) != Path(DEFAULT_DATA_DIR):
            candidates = [Path(self.data_dir)]
        else:
            candidates = [
                Path(self.data_dir),
                Path("data/raw/cic_ids2018"),
                Path("Data Sets/CSE-CIC-IDS2018"),
                Path("data/raw/CSE-CIC-IDS2018"),
            ]

        for directory in candidates:
            if directory.exists() and directory.is_dir():
                parquets = sorted(directory.glob("*.parquet"))
                if parquets:
                    return parquets
                csvs = sorted(directory.glob("*.csv"))
                if csvs:
                    return csvs
        return []

    def sanitize_chunk(self, chunk: pd.DataFrame) -> pd.DataFrame:
        """
        Sanitize a single CSV or Parquet chunk.

        Steps:
        1. Strip whitespace from column names.
        2. Filter out embedded duplicate header lines.
        3. Strip whitespace from string/object columns.
        4. Fix 'Infilteration' typo in 'Label' column.
        5. Coerce numeric columns, turning 'Infinity' and invalid strings into NaN.

        Args:
            chunk: Input raw DataFrame chunk.

        Returns:
            pd.DataFrame: Sanitized chunk.
        """
        chunk = chunk.copy()

        # 1. Clean column headers
        chunk.columns = [str(c).strip() for c in chunk.columns]

        # 2. Filter embedded duplicate header rows
        if "Label" in chunk.columns:
            chunk = chunk[chunk["Label"].astype(str).str.strip() != "Label"]
        if "Protocol" in chunk.columns:
            chunk = chunk[chunk["Protocol"].astype(str).str.strip() != "Protocol"]

        if chunk.empty:
            return chunk

        # 3. Strip string columns and fix label typo
        for col in chunk.columns:
            if chunk[col].dtype == object or isinstance(chunk[col].dtype, pd.StringDtype):
                chunk[col] = chunk[col].astype(str).str.strip()

        if "Label" in chunk.columns:
            chunk["Label"] = chunk["Label"].replace({"Infilteration": "Infiltration"})

        # 4. Coerce numeric columns to float/int, converting 'Infinity' to NaN
        non_numeric_cols = {"Label", "Timestamp"}
        for col in chunk.columns:
            if col not in non_numeric_cols:
                numeric_series = pd.to_numeric(chunk[col], errors="coerce")
                chunk[col] = numeric_series.replace([np.inf, -np.inf], np.nan)

        return chunk

    def load_raw(self, sample_n: int | None = None) -> pd.DataFrame:
        """
        Load raw CSE-CIC-IDS2018 records from disk or synthetic mock generator.

        Args:
            sample_n: Optional row limit for loading.

        Returns:
            pd.DataFrame: Sanitized raw records with 80 original features.
        """
        files = self._locate_files()

        if not files:
            if self.mock_fallback:
                logger.info("Raw CIC-IDS2018 files not found. Using synthetic mock fallback.")
                n_rows = sample_n if (sample_n is not None and sample_n > 0) else 200
                return generate_mock_cic_ids2018(n_rows=n_rows)
            raise FileNotFoundError(
                f"CSE-CIC-IDS2018 dataset files not found in {self.data_dir} or fallback paths."
            )

        chunks: list[pd.DataFrame] = []
        rows_accumulated = 0

        for file in files:
            logger.info(f"Reading CIC-IDS2018 file: {file}")
            if file.suffix == ".parquet":
                df = pd.read_parquet(file)
                sanitized = self.sanitize_chunk(df)
                chunks.append(sanitized)
                rows_accumulated += len(sanitized)
            elif file.suffix == ".csv":
                reader = pd.read_csv(
                    file,
                    chunksize=self.chunksize,
                    low_memory=False,
                    dtype=str,
                )
                for raw_chunk in reader:
                    sanitized = self.sanitize_chunk(raw_chunk)
                    if not sanitized.empty:
                        chunks.append(sanitized)
                        rows_accumulated += len(sanitized)
                    if sample_n is not None and rows_accumulated >= sample_n * 2:
                        break

            if sample_n is not None and rows_accumulated >= sample_n * 2:
                break

        if not chunks:
            if self.mock_fallback:
                return generate_mock_cic_ids2018(n_rows=sample_n or 200)
            raise FileNotFoundError(f"Failed to read valid records from {files}")

        combined = pd.concat(chunks, ignore_index=True)
        return combined

    def _map_protocol(self, df: pd.DataFrame) -> pd.Series:
        """
        Map CIC-IDS2018 'Protocol' column to canonical protocol categories.

        Maps IANA numbers:
        - 6 -> 'TCP'
        - 17 -> 'UDP'
        - 1 -> 'ICMP'
        - all others -> 'OTHER'
        """
        if "Protocol" not in df.columns:
            return pd.Series(["OTHER"] * len(df), index=df.index)

        def map_iana(val: Any) -> str:
            try:
                num = int(float(val))
                if num == 6:
                    return "TCP"
                elif num == 17:
                    return "UDP"
                elif num == 1:
                    return "ICMP"
                return "OTHER"
            except (ValueError, TypeError):
                s = str(val).strip().upper()
                if "TCP" in s:
                    return "TCP"
                if "UDP" in s:
                    return "UDP"
                if "ICMP" in s:
                    return "ICMP"
                return "OTHER"

        return df["Protocol"].map(map_iana)
