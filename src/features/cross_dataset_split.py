"""
Cross-Dataset Feature Mapping and Schema Alignment.

Maps UNSW-NB15 network flow records to the CIC-IDS2017 77-feature schema
based on declarative mappings defined in configs/cross_dataset_mapping.yaml.
Unmappable features are explicitly tracked and left as NaN without silent imputation.
"""

import logging
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import yaml

logger = logging.getLogger(__name__)


def load_mapping_config(config_path: str | Path = "configs/cross_dataset_mapping.yaml") -> dict[str, Any]:
    """
    Load the cross-dataset YAML mapping specification.

    Args:
        config_path: Path to the YAML mapping configuration file.

    Returns:
        dict: Parsed mapping configuration dictionary.

    Raises:
        FileNotFoundError: If configuration file does not exist.
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Mapping configuration not found at {path.resolve()}")

    with open(path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    return config


def map_protocol_value(val: Any, proto_map: dict[str, int]) -> int:
    """
    Map protocol field to standard numeric IANA protocol ID.

    Args:
        val: Protocol value (string, integer, or category).
        proto_map: Dictionary mapping protocol names to integer IDs.

    Returns:
        int: Mapped protocol number.
    """
    if pd.isna(val):
        return proto_map.get("other", 0)

    val_str = str(val).strip().lower()
    if val_str in proto_map:
        return proto_map[val_str]
    if val_str.isdigit():
        return int(val_str)
    return proto_map.get("other", 0)


def map_unsw_to_cic(
    df: pd.DataFrame,
    config_path: str | Path = "configs/cross_dataset_mapping.yaml",
    expected_columns_path: str | Path = "saved_models/full_feature_cols.joblib",
) -> tuple[pd.DataFrame, list[str], list[str]]:
    """
    Map UNSW-NB15 features into the CIC-IDS2017 schema.

    Genuinely equivalent features are calculated and mapped into the target
    schema. All unmappable features are explicitly assigned NaN values and
    tracked in the unmapped list. Never silently imputes missing values.

    Args:
        df: Input DataFrame containing UNSW-NB15 records.
        config_path: Path to YAML mapping configuration.
        expected_columns_path: Path to serialized list of 77 target features.

    Returns:
        tuple containing:
            - aligned_df (pd.DataFrame): 77-column DataFrame with NaNs for unmapped features.
            - mapped_columns (list[str]): Names of successfully mapped features.
            - unmapped_columns (list[str]): Names of unmappable features explicitly left as NaN.

    Raises:
        ValueError: If input DataFrame is empty or missing required base columns.
    """
    if df.empty:
        raise ValueError("Input DataFrame is empty.")

    config = load_mapping_config(config_path)
    mappings = config.get("mappings", {})
    proto_map = config.get("protocol_number_map", {"tcp": 6, "udp": 17, "icmp": 1, "other": 0})

    # Load canonical 77-feature column ordering
    cols_path = Path(expected_columns_path)
    if cols_path.exists():
        target_columns: list[str] = joblib.load(cols_path)
    else:
        # Fallback to configured target columns or keys
        logger.warning(f"Target columns file {cols_path} not found. Constructing from config.")
        target_columns = list(mappings.keys()) + config.get("unmappable_features", [])

    aligned = pd.DataFrame(index=df.index)
    mapped_columns: list[str] = []

    # Map direct and derived genuine features
    for target_col, spec in mappings.items():
        source_type = spec.get("source_type")
        try:
            if source_type == "direct":
                src_col = spec["source_col"]
                if src_col in df.columns:
                    aligned[target_col] = pd.to_numeric(df[src_col], errors="coerce").astype(float)
                    mapped_columns.append(target_col)
                else:
                    logger.warning(f"Source column '{src_col}' not found for '{target_col}'.")
                    aligned[target_col] = np.nan

            elif source_type == "derived":
                formula = spec["formula"]
                if formula == "dur * 1e6":
                    aligned[target_col] = (pd.to_numeric(df["dur"], errors="coerce") * 1e6).astype(float)
                    mapped_columns.append(target_col)
                elif formula == "rate":
                    aligned[target_col] = pd.to_numeric(df["rate"], errors="coerce").astype(float)
                    mapped_columns.append(target_col)
                elif formula == "(sbytes + dbytes) / dur":
                    tot_bytes = pd.to_numeric(df["sbytes"], errors="coerce") + pd.to_numeric(df["dbytes"], errors="coerce")
                    dur = pd.to_numeric(df["dur"], errors="coerce")
                    aligned[target_col] = np.where(dur > 0, tot_bytes / dur, 0.0)
                    mapped_columns.append(target_col)
                elif formula == "(sbytes + dbytes) / (spkts + dpkts)":
                    tot_bytes = pd.to_numeric(df["sbytes"], errors="coerce") + pd.to_numeric(df["dbytes"], errors="coerce")
                    tot_pkts = pd.to_numeric(df["spkts"], errors="coerce") + pd.to_numeric(df["dpkts"], errors="coerce")
                    aligned[target_col] = np.where(tot_pkts > 0, tot_bytes / tot_pkts, 0.0)
                    mapped_columns.append(target_col)
                elif formula == "dpkts / spkts":
                    spkts = pd.to_numeric(df["spkts"], errors="coerce")
                    dpkts = pd.to_numeric(df["dpkts"], errors="coerce")
                    aligned[target_col] = np.where(spkts > 0, dpkts / spkts, 0.0)
                    mapped_columns.append(target_col)
                else:
                    logger.warning(f"Unrecognized formula '{formula}' for '{target_col}'.")
                    aligned[target_col] = np.nan

            elif source_type == "protocol_mapping":
                src_col = spec.get("source_col", "proto")
                if src_col in df.columns:
                    aligned[target_col] = df[src_col].apply(lambda p: map_protocol_value(p, proto_map)).astype(float)
                    mapped_columns.append(target_col)
                else:
                    logger.warning(f"Protocol source column '{src_col}' not found.")
                    aligned[target_col] = np.nan

        except Exception as err:
            logger.error(f"Error mapping feature '{target_col}': {err}")
            aligned[target_col] = np.nan

    # Identify all unmapped target features
    unmapped_columns = [col for col in target_columns if col not in mapped_columns]
    for col in unmapped_columns:
        aligned[col] = np.nan

    # Reorder columns to exactly match expected target schema
    aligned = aligned[target_columns].copy()

    # Retain ground truth label if present
    lbl_cfg = config.get("label_mapping", {})
    src_lbl = lbl_cfg.get("source_col", "label")
    tgt_lbl = lbl_cfg.get("target_col", "is_attack")
    if src_lbl in df.columns:
        aligned[tgt_lbl] = pd.to_numeric(df[src_lbl], errors="coerce").fillna(0).astype(int)

    logger.info(
        f"Mapped {len(mapped_columns)} features to CIC-IDS2017 schema. "
        f"{len(unmapped_columns)} features left as NaN (unmappable)."
    )
    return aligned, mapped_columns, unmapped_columns


def load_unsw_dataset(data_dir: Path | str | None = None) -> pd.DataFrame:
    """
    Load UNSW-NB15 dataset files from raw or standard directory paths.

    Checks data_dir if provided, then data/raw/UNSW-NB15, then Data Sets/UNSW-NB15.
    Degrades gracefully by returning an empty DataFrame if no files are found.

    Args:
        data_dir: Optional specific directory path to inspect.

    Returns:
        pd.DataFrame: Concatenated UNSW-NB15 data, or empty DataFrame if missing.
    """
    search_dirs: list[Path] = []
    if data_dir is not None:
        search_dirs.append(Path(data_dir))
    else:
        search_dirs.extend([
            Path("data/raw/UNSW-NB15"),
            Path("Data Sets/UNSW-NB15"),
            Path("data/raw"),
        ])

    found_files: list[Path] = []
    for directory in search_dirs:
        if directory.exists() and directory.is_dir():
            parquet_files = sorted(directory.glob("*.parquet"))
            csv_files = sorted(directory.glob("*.csv"))
            all_files = parquet_files if parquet_files else csv_files
            if all_files:
                found_files = all_files
                logger.info(f"Located UNSW-NB15 data in {directory} ({len(found_files)} files)")
                break

    if not found_files:
        logger.warning("No UNSW-NB15 data files found across candidate directories.")
        return pd.DataFrame()

    dfs = []
    for filepath in found_files:
        logger.info(f"Reading {filepath.name}...")
        if filepath.suffix == ".parquet":
            dfs.append(pd.read_parquet(filepath))
        elif filepath.suffix == ".csv":
            dfs.append(pd.read_csv(filepath))

    if not dfs:
        return pd.DataFrame()

    combined = pd.concat(dfs, ignore_index=True)
    logger.info(f"Loaded UNSW-NB15 dataset with {len(combined)} rows, {len(combined.columns)} columns.")
    return combined
