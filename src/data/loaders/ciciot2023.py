"""
CIC-IoT-2023 (CICIOT2023) dataset loader.

Implements chunked streaming ingestion for large-scale multi-file IoT traffic,
handling inf/nan coercion, 34-class attack mapping, and protocol indicator normalization.
"""

import logging
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd

from src.data.loaders.base import BaseDatasetLoader
from tests.fixtures.synthetic_datasets import generate_mock_ciciot2023

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path("configs/dataset_schemas/ciciot2023.yaml")
DEFAULT_DATA_DIR = Path("data/raw/ciciot2023")
CHUNK_SIZE = 50_000


class CICIOT2023Loader(BaseDatasetLoader):
    """
    Dataset loader for CIC-IoT-2023 benchmark.

    Streams 47 raw IoT flow features across CSV/Parquet partition files,
    replaces infinite values with NaN, and maps 34 attack types into cyber meta-categories.
    """

    def __init__(
        self,
        data_dir: str | Path = DEFAULT_DATA_DIR,
        config_path: str | Path = DEFAULT_CONFIG_PATH,
        mock_fallback: bool = True,
        chunksize: int = CHUNK_SIZE,
    ) -> None:
        """
        Initialize CIC-IoT-2023 loader.

        Args:
            data_dir: Directory containing raw partition CSV/Parquet files.
            config_path: Path to ciciot2023.yaml schema specification.
            mock_fallback: If True, falls back to synthetic mock data when raw files are missing.
            chunksize: Chunk size for streaming CSV ingestion.
        """
        super().__init__(data_dir=data_dir, config_path=config_path, mock_fallback=mock_fallback)
        self.chunksize = chunksize

    def _locate_files(self) -> list[Path]:
        """Locate CSV or Parquet files across candidate directory paths."""
        if Path(self.data_dir) != Path(DEFAULT_DATA_DIR):
            candidates = [Path(self.data_dir)]
        else:
            candidates = [
                Path(self.data_dir),
                Path("data/raw/ciciot2023"),
                Path("Data Sets/CIC-IoT-2023"),
                Path("data/raw/CIC-IoT-2023"),
                Path("data/raw/CICIOT2023"),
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
        Sanitize an IoT data chunk.

        Steps:
        1. Strip whitespace from column names.
        2. Filter out duplicate header rows.
        3. Strip string columns.
        4. Coerce numeric features, converting 'Infinity' to NaN.

        Args:
            chunk: Input DataFrame chunk.

        Returns:
            pd.DataFrame: Sanitized chunk.
        """
        chunk = chunk.copy()
        chunk.columns = [str(c).strip() for c in chunk.columns]

        if "label" in chunk.columns:
            chunk = chunk[chunk["label"].astype(str).str.strip() != "label"]
            chunk["label"] = chunk["label"].astype(str).str.strip()

        if chunk.empty:
            return chunk

        for col in chunk.columns:
            if col != "label":
                numeric_series = pd.to_numeric(chunk[col], errors="coerce")
                chunk[col] = numeric_series.replace([np.inf, -np.inf], np.nan)

        return chunk

    def load_raw(self, sample_n: int | None = None) -> pd.DataFrame:
        """
        Load raw CIC-IoT-2023 flow records from disk partitions or mock generator.

        Args:
            sample_n: Optional row limit for loading.

        Returns:
            pd.DataFrame: Sanitized raw records with 47 original columns.
        """
        files = self._locate_files()

        if not files:
            if self.mock_fallback:
                logger.info("Raw CICIOT2023 files not found. Using synthetic mock fallback.")
                n_rows = sample_n if (sample_n is not None and sample_n > 0) else 200
                return generate_mock_ciciot2023(n_rows=n_rows)
            raise FileNotFoundError(
                f"CIC-IoT-2023 dataset files not found in {self.data_dir} or fallback paths."
            )

        chunks: list[pd.DataFrame] = []
        rows_accumulated = 0

        for file in files:
            logger.info(f"Reading CICIOT2023 file: {file}")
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
                return generate_mock_ciciot2023(n_rows=sample_n or 200)
            raise FileNotFoundError(f"Failed to read valid records from {files}")

        combined = pd.concat(chunks, ignore_index=True)
        return combined

    def _map_protocol(self, df: pd.DataFrame) -> pd.Series:
        """
        Map CICIOT2023 protocol features to canonical protocol categories.

        Evaluates 'Protocol Type' numeric IANA values (6=TCP, 17=UDP, 1=ICMP)
        and binary indicator columns (TCP, UDP, ICMP).
        """
        result = pd.Series(["OTHER"] * len(df), index=df.index)

        # Check Protocol Type numeric column
        if "Protocol Type" in df.columns:
            proto_num = pd.to_numeric(df["Protocol Type"], errors="coerce")
            result.loc[proto_num == 6] = "TCP"
            result.loc[proto_num == 17] = "UDP"
            result.loc[proto_num == 1] = "ICMP"

        # Check binary indicator columns for rows not yet matched
        if "TCP" in df.columns:
            tcp_val = pd.to_numeric(df["TCP"], errors="coerce")
            result.loc[(result == "OTHER") & (tcp_val == 1)] = "TCP"

        if "UDP" in df.columns:
            udp_val = pd.to_numeric(df["UDP"], errors="coerce")
            result.loc[(result == "OTHER") & (udp_val == 1)] = "UDP"

        if "ICMP" in df.columns:
            icmp_val = pd.to_numeric(df["ICMP"], errors="coerce")
            result.loc[(result == "OTHER") & (icmp_val == 1)] = "ICMP"

        return result
