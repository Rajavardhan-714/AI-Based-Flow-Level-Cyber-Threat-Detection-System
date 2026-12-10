"""
Time/Flow-Aware Dataset Splitting & Leakage Gates (Phase 19 — SPLIT-01, SPLIT-02)

Partitions validated captured-export DataFrames into train, val, and test splits
respecting temporal ordering (captured_at) and optional group boundaries (e.g.
src_ip), with automated leakage and class-presence gates.
"""

from __future__ import annotations

import pandas as pd

from src.data.captured_export import validate_training_export


class SplitLeakageError(ValueError):
    """Raised when train/val/test splits violate temporal, group, or class-presence gates."""


def _parse_utc_timestamps(df: pd.DataFrame) -> pd.Series:
    if "captured_at" not in df.columns:
        raise SplitLeakageError("Missing required 'captured_at' column for temporal split.")
    ts = pd.to_datetime(df["captured_at"], utc=True, errors="coerce")
    if ts.isna().any():
        raise SplitLeakageError("Invalid or null 'captured_at' timestamp detected.")
    return ts


def validate_split_leakage(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    *,
    group_col: str | None = None,
    enforce_temporal_order: bool = True,
    min_classes_per_split: int = 2,
) -> None:
    """
    Verify zero flow_id/group overlap, temporal ordering, and minimum class presence.

    Raises:
        SplitLeakageError: On any split leakage or class-presence failure.
    """
    splits = (("train", train_df), ("val", val_df), ("test", test_df))
    for name, part in splits:
        if part.empty:
            raise SplitLeakageError(f"Split '{name}' is empty.")
        if "flow_id" not in part.columns:
            raise SplitLeakageError(f"Split '{name}' is missing 'flow_id'.")
        if part["flow_id"].isna().any():
            raise SplitLeakageError(f"Split '{name}' contains null flow_id values.")

    # 1. Zero flow_id overlap across all split pairs
    train_ids = set(train_df["flow_id"].astype(str))
    val_ids = set(val_df["flow_id"].astype(str))
    test_ids = set(test_df["flow_id"].astype(str))
    if train_ids & val_ids or val_ids & test_ids or train_ids & test_ids:
        raise SplitLeakageError("flow_id overlap detected across train/val/test splits.")

    # 2. Zero group_col overlap when group-aware splitting is active
    if group_col is not None:
        for name, part in splits:
            if group_col not in part.columns:
                raise SplitLeakageError(f"Group column '{group_col}' missing in '{name}'.")
        train_g = set(train_df[group_col].astype(str))
        val_g = set(val_df[group_col].astype(str))
        test_g = set(test_df[group_col].astype(str))
        if train_g & val_g or val_g & test_g or train_g & test_g:
            raise SplitLeakageError(
                f"Group '{group_col}' overlap detected across train/val/test splits."
            )

    # 3. Non-decreasing temporal ordering across splits
    if enforce_temporal_order:
        train_ts = _parse_utc_timestamps(train_df)
        val_ts = _parse_utc_timestamps(val_df)
        test_ts = _parse_utc_timestamps(test_df)
        if train_ts.max() > val_ts.min():
            raise SplitLeakageError(
                "Temporal leakage: max(train.captured_at) exceeds min(val.captured_at)."
            )
        if val_ts.max() > test_ts.min():
            raise SplitLeakageError(
                "Temporal leakage: max(val.captured_at) exceeds min(test.captured_at)."
            )

    # 4. Minimum class presence per split
    for name, part in splits:
        if "label_binary" not in part.columns:
            raise SplitLeakageError(f"Split '{name}' is missing 'label_binary'.")
        n_classes = int(part["label_binary"].nunique(dropna=True))
        if n_classes < min_classes_per_split:
            raise SplitLeakageError(
                f"Split '{name}' has {n_classes} distinct label_binary classes; "
                f"expected >= {min_classes_per_split}."
            )


def split_captured_temporal(
    df: pd.DataFrame,
    *,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    group_col: str | None = None,
    min_classes_per_split: int = 2,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Deterministically split a validated captured-export DataFrame into
    ``(train_df, val_df, test_df)`` respecting temporal ordering and optional groups.
    """
    if train_ratio <= 0 or val_ratio <= 0 or test_ratio <= 0:
        raise ValueError("train_ratio, val_ratio, and test_ratio must all be > 0.")
    if abs((train_ratio + val_ratio + test_ratio) - 1.0) > 1e-6:
        raise ValueError("train_ratio + val_ratio + test_ratio must sum to 1.0.")

    validate_training_export(df)

    work = df.copy()
    work["_parsed_ts"] = _parse_utc_timestamps(work)
    work = work.sort_values(
        by=["_parsed_ts", "flow_id"], ascending=[True, True], kind="mergesort"
    ).reset_index(drop=True)

    n = len(work)
    if n < 3:
        raise SplitLeakageError(f"Need at least 3 rows for train/val/test split, got {n}.")

    if group_col is None:
        train_end = max(1, min(n - 2, int(round(n * train_ratio))))
        val_end = max(train_end + 1, min(n - 1, int(round(n * (train_ratio + val_ratio)))))
        train_df = work.iloc[:train_end].drop(columns=["_parsed_ts"]).reset_index(drop=True)
        val_df = work.iloc[train_end:val_end].drop(columns=["_parsed_ts"]).reset_index(drop=True)
        test_df = work.iloc[val_end:].drop(columns=["_parsed_ts"]).reset_index(drop=True)
    else:
        if group_col not in work.columns:
            raise SplitLeakageError(f"Group column '{group_col}' not found in DataFrame.")
        grouped = (
            work.groupby(work[group_col].astype(str), sort=False)["_parsed_ts"]
            .min()
            .reset_index()
            .rename(columns={group_col: "_group_key", "_parsed_ts": "_min_ts"})
            .sort_values(by=["_min_ts", "_group_key"], ascending=[True, True], kind="mergesort")
            .reset_index(drop=True)
        )
        group_keys = grouped["_group_key"].tolist()
        if len(group_keys) < 3:
            raise SplitLeakageError(
                f"Need at least 3 distinct '{group_col}' groups for train/val/test split, "
                f"got {len(group_keys)}."
            )

        group_sizes = work.groupby(work[group_col].astype(str), sort=False).size().to_dict()
        target_train = n * train_ratio
        target_train_val = n * (train_ratio + val_ratio)

        train_groups: list[str] = []
        val_groups: list[str] = []
        test_groups: list[str] = []
        cum = 0
        total_groups = len(group_keys)

        for idx, gkey in enumerate(group_keys):
            remaining_groups = total_groups - idx
            if not train_groups or (cum < target_train and remaining_groups > 2):
                train_groups.append(gkey)
            elif not val_groups or (cum < target_train_val and remaining_groups > 1):
                val_groups.append(gkey)
            else:
                test_groups.append(gkey)
            cum += int(group_sizes[gkey])

        g_series = work[group_col].astype(str)
        train_df = work[g_series.isin(set(train_groups))].drop(columns=["_parsed_ts"]).reset_index(drop=True)
        val_df = work[g_series.isin(set(val_groups))].drop(columns=["_parsed_ts"]).reset_index(drop=True)
        test_df = work[g_series.isin(set(test_groups))].drop(columns=["_parsed_ts"]).reset_index(drop=True)

    validate_split_leakage(
        train_df,
        val_df,
        test_df,
        group_col=group_col,
        enforce_temporal_order=(group_col is None),
        min_classes_per_split=min_classes_per_split,
    )
    return train_df, val_df, test_df
