"""
Deterministic 70/15/15 stratified dataset splitter for network intrusion detection.

Implements decision D-05: unified stratified splits with rare-class safety.
Guarantees pairwise disjoint index sets across train/val/test partitions
and handles singleton attack classes that would cause sklearn StratifiedShuffleSplit
to raise ValueError.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split


def split_dataset_stratified(
    df: pd.DataFrame,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    stratify_col: str = "label_multiclass",
    random_state: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Partition a DataFrame into train/val/test splits with stratified sampling.

    Handles rare attack classes where count < 2 by isolating singletons into
    the training split before performing the main stratified split, preventing
    sklearn's ValueError on classes with too few members.

    Args:
        df: Input DataFrame with a stratification column.
        train_ratio: Proportion for training set (default 0.70).
        val_ratio: Proportion for validation set (default 0.15).
        test_ratio: Proportion for test set (default 0.15).
        stratify_col: Column name used for stratification.
        random_state: Seed for deterministic reproducibility.

    Returns:
        Tuple of (train_df, val_df, test_df) with pairwise disjoint indices.

    Raises:
        ValueError: If ratios do not sum to 1.0 (within tolerance) or
                    if stratify_col is not in the DataFrame.
    """
    # --- Validate inputs ---
    ratio_sum = train_ratio + val_ratio + test_ratio
    if abs(ratio_sum - 1.0) > 1e-6:
        raise ValueError(
            f"Ratios must sum to 1.0, got {train_ratio} + {val_ratio} + {test_ratio} = {ratio_sum}"
        )

    if stratify_col not in df.columns:
        raise ValueError(
            f"Stratification column '{stratify_col}' not found in DataFrame columns: {list(df.columns)}"
        )

    if len(df) == 0:
        empty = df.iloc[:0].copy()
        return empty, empty.copy(), empty.copy()

    # --- Isolate singleton classes into training split ---
    # Classes with count < 2 cannot be split by stratified splitters
    strat_series = df[stratify_col].astype(str)
    class_counts = strat_series.value_counts()
    singleton_classes = class_counts[class_counts < 2].index.tolist()

    singleton_mask = strat_series.isin(singleton_classes)
    singleton_df = df[singleton_mask].copy()
    splittable_df = df[~singleton_mask].copy()

    if len(splittable_df) == 0:
        # All classes are singletons — put everything in train
        return df.copy(), df.iloc[:0].copy(), df.iloc[:0].copy()

    # --- Two-step stratified split on splittable portion ---
    # Step 1: 70% train vs 30% temp
    temp_ratio = val_ratio + test_ratio  # 0.30
    strat_labels = splittable_df[stratify_col].astype(str)

    # Check if any class in splittable_df still has < 2 after removing singletons
    # (shouldn't happen but defensive)
    remaining_counts = strat_labels.value_counts()
    too_few_classes = remaining_counts[remaining_counts < 2].index.tolist()
    if too_few_classes:
        extra_singleton_mask = strat_labels.isin(too_few_classes)
        singleton_df = pd.concat([singleton_df, splittable_df[extra_singleton_mask]])
        splittable_df = splittable_df[~extra_singleton_mask].copy()
        strat_labels = splittable_df[stratify_col].astype(str)

    if len(splittable_df) < 4:
        # Not enough to split — everything goes to train
        train_df = pd.concat([singleton_df, splittable_df])
        return train_df, df.iloc[:0].copy(), df.iloc[:0].copy()

    train_split, temp_split = train_test_split(
        splittable_df,
        test_size=temp_ratio,
        stratify=strat_labels,
        random_state=random_state,
    )

    # Step 2: Split temp 50/50 into val and test
    # val_ratio / (val_ratio + test_ratio) should be 0.5
    val_fraction = val_ratio / temp_ratio
    temp_strat = temp_split[stratify_col].astype(str)

    # Handle edge case where temp has singleton classes
    temp_counts = temp_strat.value_counts()
    temp_singletons = temp_counts[temp_counts < 2].index.tolist()

    if temp_singletons:
        temp_sing_mask = temp_strat.isin(temp_singletons)
        # Alternate singletons between val and test
        temp_sing_df = temp_split[temp_sing_mask]
        temp_split_rest = temp_split[~temp_sing_mask]

        if len(temp_split_rest) >= 2:
            val_split, test_split = train_test_split(
                temp_split_rest,
                test_size=(1.0 - val_fraction),
                stratify=temp_split_rest[stratify_col].astype(str),
                random_state=random_state,
            )
        else:
            val_split = temp_split_rest.iloc[:0]
            test_split = temp_split_rest.iloc[:0]

        # Alternate singleton assignment
        sing_indices = temp_sing_df.index.tolist()
        val_extras = sing_indices[::2]
        test_extras = sing_indices[1::2]
        val_split = pd.concat([val_split, temp_sing_df.loc[val_extras]])
        test_split = pd.concat([test_split, temp_sing_df.loc[test_extras]])
    else:
        val_split, test_split = train_test_split(
            temp_split,
            test_size=(1.0 - val_fraction),
            stratify=temp_strat,
            random_state=random_state,
        )

    # --- Merge singletons into training set ---
    train_df = pd.concat([train_split, singleton_df])

    # --- Assert pairwise disjoint indices ---
    train_idx = set(train_df.index)
    val_idx = set(val_split.index)
    test_idx = set(test_split.index)

    assert train_idx.isdisjoint(val_idx), "Train and val index sets overlap!"
    assert train_idx.isdisjoint(test_idx), "Train and test index sets overlap!"
    assert val_idx.isdisjoint(test_idx), "Val and test index sets overlap!"

    # Verify total count is preserved
    total = len(train_df) + len(val_split) + len(test_split)
    assert total == len(df), (
        f"Row count mismatch after split: {total} != {len(df)}"
    )

    return train_df, val_split, test_split

