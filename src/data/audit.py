"""
SHA-256 audit logging and end-to-end dataset partitioning pipeline.

Implements decision D-05: cryptographic split audit files recording row counts,
class distributions, and SHA-256 file hashes for reproducibility verification.
Audit JSON format aligns with the Phase 1 CIC-IDS2017 benchmark standard
in data/processed/splits/audit.json.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd

from src.data.splitters import split_dataset_stratified


def compute_file_sha256(filepath: Path) -> str:
    """
    Compute SHA-256 hexdigest for a file using 64KB streaming chunks.

    Args:
        filepath: Path to file to hash.

    Returns:
        Lowercase hexadecimal SHA-256 digest string.

    Raises:
        FileNotFoundError: If filepath does not exist.
    """
    if not filepath.exists():
        raise FileNotFoundError(f"Cannot compute SHA-256: file not found at {filepath}")

    sha = hashlib.sha256()
    with open(filepath, "rb") as f:
        while True:
            chunk = f.read(65536)  # 64KB chunks
            if not chunk:
                break
            sha.update(chunk)
    return sha.hexdigest()


def generate_and_save_split_audit(
    dataset_name: str,
    raw_count: int,
    cleaned_count: int,
    dropped_dupes: int,
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    train_path: Path,
    val_path: Path,
    test_path: Path,
    audit_path: Path,
    label_col: str = "label_multiclass",
) -> dict[str, Any]:
    """
    Generate and persist a structured audit JSON for a dataset split.

    Records step counts, class distributions per split, and SHA-256 file hashes.
    Format aligns with the Phase 1 CIC-IDS2017 audit.json standard.

    Args:
        dataset_name: Identifier for the dataset (e.g., 'unsw_nb15').
        raw_count: Number of rows in the raw loaded dataset.
        cleaned_count: Number of rows after cleaning/deduplication.
        dropped_dupes: Number of duplicate rows removed.
        train_df: Training split DataFrame.
        val_df: Validation split DataFrame.
        test_df: Test split DataFrame.
        train_path: Path where train parquet is persisted.
        val_path: Path where val parquet is persisted.
        test_path: Path where test parquet is persisted.
        audit_path: Path to write the audit.json file.
        label_col: Column name for class distribution analysis.

    Returns:
        The audit dictionary that was written to disk.
    """
    split_train_rows = len(train_df)
    split_val_rows = len(val_df)
    split_test_rows = len(test_df)
    split_total = split_train_rows + split_val_rows + split_test_rows

    # Class distributions per split
    def _class_dist(df: pd.DataFrame) -> dict[str, int]:
        if label_col in df.columns:
            return df[label_col].astype(str).value_counts().to_dict()
        return {}

    # Compute SHA-256 hashes for persisted files
    sha256_hashes: dict[str, str] = {}
    for name, path in [("train", train_path), ("val", val_path), ("test", test_path)]:
        if path.exists():
            sha256_hashes[name] = compute_file_sha256(path)

    audit: dict[str, Any] = {
        "dataset_name": dataset_name,
        "step1_raw_rows": raw_count,
        "step2_cleaned_rows": cleaned_count,
        "step3_dropped_duplicates": dropped_dupes,
        "split_train_rows": split_train_rows,
        "split_val_rows": split_val_rows,
        "split_test_rows": split_test_rows,
        "split_total_rows": split_total,
        "arithmetic_reconciled": (split_total == cleaned_count),
        "class_distributions": {
            "train": _class_dist(train_df),
            "val": _class_dist(val_df),
            "test": _class_dist(test_df),
        },
        "sha256_hashes": sha256_hashes,
    }

    # Persist to disk
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    with open(audit_path, "w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2, default=str)

    return audit


def partition_and_persist_dataset(
    loader: Any,
    output_dir: Path,
    sample_n: int | None = None,
    random_state: int = 42,
) -> dict[str, Any]:
    """
    Execute the full ingestion → split → persist → audit pipeline for a dataset.

    Steps:
    1. Load raw data via the loader's load() method.
    2. Count raw rows for audit tracking.
    3. Drop exact-duplicate rows and record counts.
    4. Perform deterministic 70/15/15 stratified split.
    5. Persist train/val/test as parquet files.
    6. Generate and save audit.json with SHA-256 hashes.

    Args:
        loader: A BaseDatasetLoader instance (or any object with .load() and
                .schema_config['source_identifier']).
        output_dir: Directory to write split parquets and audit.json.
        sample_n: Optional row limit passed to loader.load().
        random_state: Seed for deterministic reproducibility.

    Returns:
        The audit dictionary from generate_and_save_split_audit().
    """
    # Step 1: Load
    df = loader.load(sample_n=sample_n)
    raw_count = len(df)

    # Step 2: Deduplicate
    df_clean = df.drop_duplicates()
    cleaned_count = len(df_clean)
    dropped_dupes = raw_count - cleaned_count

    # Step 3: Reset index for clean splitting
    df_clean = df_clean.reset_index(drop=True)

    # Step 4: Stratified split
    train_df, val_df, test_df = split_dataset_stratified(
        df_clean,
        train_ratio=0.70,
        val_ratio=0.15,
        test_ratio=0.15,
        stratify_col="label_multiclass",
        random_state=random_state,
    )

    # Step 5: Persist to parquet
    dataset_name = str(loader.schema_config.get("source_identifier", "unknown"))
    dataset_dir = output_dir / dataset_name
    dataset_dir.mkdir(parents=True, exist_ok=True)

    train_path = dataset_dir / "train.parquet"
    val_path = dataset_dir / "val.parquet"
    test_path = dataset_dir / "test.parquet"

    train_df.to_parquet(train_path, index=False)
    val_df.to_parquet(val_path, index=False)
    test_df.to_parquet(test_path, index=False)

    # Step 6: Audit
    audit_path = dataset_dir / "audit.json"
    audit = generate_and_save_split_audit(
        dataset_name=dataset_name,
        raw_count=raw_count,
        cleaned_count=cleaned_count,
        dropped_dupes=dropped_dupes,
        train_df=train_df,
        val_df=val_df,
        test_df=test_df,
        train_path=train_path,
        val_path=val_path,
        test_path=test_path,
        audit_path=audit_path,
    )

    return audit

